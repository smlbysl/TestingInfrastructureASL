"""Station file: every logical interface of the project on one line, with what carries it and all its settings.

    # stations/lab2.toml          pytest --station=lab2   (unittest: ASL_STATION=lab2)
    station_check = true                         # optional run settings of this station (asl_testing/station/settings.py):
                                                 # station_check, station_apply, strict, requirements,
                                                 # hardware, [report]
    project  = "dev.project:DevProject"          # message base of the project (module:class)
    channels = "dev.channels:DevChannels"        # optional: ChannelSet (default: the channels of the messages)
    bench    = "dev.benches:LabBench"            # optional: a Bench class that adds to the station (power ...)

    [httpcom]                                    # the HttpCom service of the station (lines with via = "httpcom")
    url    = "http://127.0.0.1:8080"
    ini    = "C:/HttpCom/config/httpcom.ini"
    start  = "C:/HttpCom/HttpCom.exe"
    client = "dev.station_tools:make_client"     # HttpClient of the lab for the adapter and the tool
    config_check = "apply"                       # open: write + read back the configs ("verify": only compare)

    [interfaces]
    "rs422.p1"    = { via = "httpcom", com = "COM3", baudrate = 115200, config = { buffersize = 500 } }
    "ethernet.p1" = { via = "httpcom", ip = "192.168.1.50", port = 5000, local_port = 5001 }
    "rs485.p1"    = { via = "serial", com = "COM6", baudrate = 9600 }
    "ethernet.p2" = { via = "udp", ip = "192.168.1.51", port = 5000, local_port = 5002 }

    [power]                                      # supply of the DUT (asl_testing/psu/): bench.power
    type = "cpx400dp"
    host = "10.0.0.5"                            # LAN (transport = "tcp", port 9221 by default)
    switch = [1]                                 # outputs bench.power.on() / off() switch
    [power.output.1]                             # written when the bench opens; a test may change them
    voltage = 28.0
    current = 1.5

The name of a line is the channel's logical name (Channel("rs422.p1")); via says what carries it (a built-in name
such as "serial", or "module:Class" of an adapter outside the library; station/via.py)
and the rest are the settings of that line. For HttpCom the settings go to its INI (asl station apply) and
config = {...} to its interface config (when the adapter opens). stations/local.toml (not in the repository) is
laid over the selected file.

Where: the project root is the folder of pyproject.toml or pytest.ini (found upwards from the current folder);
it is put on sys.path. Station files are in <root>/stations, or [tool.asl] stations in pyproject.toml;
--station takes a name or a path. [tool.asl] project / channels / bench in
pyproject.toml are defaults of every station file; [tool.asl] station is the station when none is selected.
"""

__author__ = "İsmail Baysal"

import importlib
import os
import sys
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel, Link
from asl_testing.station.errors import StationError
from asl_testing.station.via import find_via
from asl_testing.station.vias.httpcom import httpcom_config, httpcom_number

LINKS = [link.value for link in Link]
TOP_KEYS = {"project", "channels", "bench", "httpcom", "interfaces", "power", "manual", "signals", "variant",
            "station_check", "station_apply", "strict", "requirements", "hardware", "report"}   # settings.RUN_KEYS


# ---------------------------------------------------------------- where

def find_root(start: Optional[Path] = None) -> Path:
    """Folder of the nearest pyproject.toml or pytest.ini, upwards from start (default: current folder)."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "pyproject.toml").is_file() or (folder / "pytest.ini").is_file():
            return folder
    return here


def tool_settings(root: Path) -> dict:
    """[tool.asl] of the project's pyproject.toml ({} without one)."""
    path = root / "pyproject.toml"
    return read_toml(path).get("tool", {}).get("asl", {}) if path.is_file() else {}


def stations_folder(root: Optional[Path] = None) -> Path:
    """[tool.asl] stations, or <root>/stations."""
    root = root or find_root()
    folder = tool_settings(root).get("stations")
    return root / folder if folder else root / "stations"


def default_station(start: Optional[Path] = None) -> Optional[str]:
    """[tool.asl] station of the project's pyproject.toml: the station when none is selected (None without)."""
    return tool_settings(find_root(start)).get("station")


def import_object(spec: str, root: Optional[Path] = None) -> Any:
    """ "package.module:Name" -> the object (the project root is put on sys.path first)."""
    if root is not None and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    module, sep, name = spec.partition(":")
    if not sep:
        raise StationError(f"{spec!r}: \"module:Name\" expected")
    try:
        obj = importlib.import_module(module)
        for part in name.split("."):
            obj = getattr(obj, part)
    except (ImportError, AttributeError) as error:
        raise StationError(f"cannot import {spec}: {error}") from None
    return obj


# ---------------------------------------------------------------- the file

class Station:
    def __init__(self, name: str, data: dict, path: Optional[Path] = None, root: Optional[Path] = None):
        self.name = name
        self.data = data
        self.path = path
        self.root = root
        self.lines: dict[str, dict] = {}            # logical name -> settings of the line (via ...)
        problems = [f"unknown key {key!r} (keys: {', '.join(sorted(TOP_KEYS))})" for key in data if key not in TOP_KEYS]
        for entry, value in _entries(data.get("interfaces") or {}):
            link, _, port = entry.partition(".")
            if link not in LINKS:
                problems.append(f"{entry}: unknown link {link!r} (links: {', '.join(LINKS)})")
            elif not port:
                problems.append(f"{entry}: \"link.port\" expected, e.g. \"rs422.p1\"")
            elif not isinstance(value, dict) or "via" not in value:
                problems.append(f"{entry}: {{ via = \"...\", settings ... }} expected")
            else:
                self.lines[entry] = dict(value)
        if problems:
            raise StationError(self._message(problems))

    # ---------------------------------------------------------------- loading

    @classmethod
    def load(cls, name: Union[str, Path], folder: Optional[Path] = None, root: Optional[Path] = None) -> "Station":
        """A station by name (<stations>/<name>.toml) or by path; local.toml of its folder is laid over it.
        [tool.asl] of pyproject.toml gives the defaults (project, channels, bench)."""
        root = root or find_root()
        text = str(name)
        if text.endswith(".toml") or os.sep in text or "/" in text:
            path = Path(text) if Path(text).is_absolute() else Path.cwd() / text
        else:
            folder = Path(folder) if folder is not None else stations_folder(root)
            path = folder / f"{text}.toml"
            if not path.is_file():
                known = sorted(p.stem for p in folder.glob("*.toml") if p.stem != "local") if folder.is_dir() else []
                raise StationError(f"no station file {path} (stations: {', '.join(known) or 'none'})")
        if not path.is_file():
            raise StationError(f"no station file {path}")
        data = read_toml(path)
        local = path.parent / "local.toml"
        if local.is_file() and local != path:
            data = merge(data, read_toml(local))
        defaults = {k: v for k, v in tool_settings(root).items() if k in ("project", "channels", "bench", "signals", "variant")}
        return cls(path.stem, {**defaults, **data}, path, root)

    # ---------------------------------------------------------------- what the file says

    @property
    def httpcom(self) -> dict:
        """[httpcom]: url, ini, start, stop, client, ini_format, service ... The embedded service's defaults
        (asl_testing/adapter/httpcom/service/defaults.toml) with the file's [httpcom] over them."""
        from asl_testing.station.httpcom import embedded_defaults
        return {**embedded_defaults(), **(self.data.get("httpcom") or {})}

    @property
    def manual(self) -> Optional[dict]:
        """[manual]: operator popups: ask = "module:function", confirm = "module:function", or auto = true."""
        return self.data.get("manual")

    @property
    def power(self) -> Optional[dict]:
        """[power]: the supply of the DUT (type, transport settings, switch, [power.output.N] values)."""
        return self.data.get("power")

    def import_(self, spec: str) -> Any:
        return import_object(spec, self.root)

    def projects(self) -> list[type]:
        """Message bases of project = "module:Class" (one, or a list)."""
        specs = self.data.get("project")
        if not specs:
            return []
        return [self.import_(s) for s in ([specs] if isinstance(specs, str) else specs)]

    def channels(self) -> list[Channel]:
        """channels = "module:ChannelSet", or the channels the message classes of the projects name."""
        spec = self.data.get("channels")
        if spec:
            chset = self.import_(spec)
            return list(chset.all()) if hasattr(chset, "all") else list(chset)
        return channels_of(self.projects())

    def bench_class(self):
        """bench = "module:Class" (a Bench subclass), or None."""
        spec = self.data.get("bench")
        return self.import_(spec) if spec and ":" in spec else None

    def line(self, channel: Channel) -> dict:
        """Settings of the channel's line (with via)."""
        try:
            return self.lines[channel.key]
        except KeyError:
            raise StationError(f"station {self.name}: {channel} ({channel.key}) is not in [interfaces]") from None

    def via_of(self, channel: Channel) -> str:
        return self.line(channel)["via"]

    def lines_via(self, name: str, channels: Iterable[Channel]) -> dict[Channel, dict]:
        """channel -> line settings of the channels that go through via = name."""
        return {ch: self.settings(ch) for ch in channels if self.lines.get(ch.key, {}).get("via") == name}

    def settings(self, channel: Channel) -> dict:
        """Settings of the channel's line without via."""
        return {k: v for k, v in self.line(channel).items() if k != "via"}

    # ---------------------------------------------------------------- HttpCom lines

    def httpcom_configs(self, channels: Iterable[Channel]) -> dict:
        """channel -> config object of the httpcom lines that have config = {...} (written when the adapter opens)."""
        found = {}
        for ch, line in self.lines_via("httpcom", channels).items():
            config = httpcom_config(ch, line)
            if config is not None:
                found[ch] = config
        return found

    def httpcom_interfaces(self, channels: Iterable[Channel], via: str = "httpcom") -> dict:
        """channel -> HttpCom interface number of the lines through via."""
        return {ch: httpcom_number(ch, line) for ch, line in self.lines_via(via, channels).items()}

    # ---------------------------------------------------------------- check and adapters

    def check(self, channels: Iterable[Channel]) -> None:
        """Every channel has a line, every line a channel, via / settings / links fit, no place is used twice.
        Nothing is opened. StationError lists every problem."""
        channels = list(channels)
        problems = []
        if self.power is not None:
            from asl_testing.psu import check_power
            problems += check_power(self.power)
        if self.manual is not None:
            unknown = set(self.manual) - {"ask", "confirm", "auto"}
            if unknown:
                problems.append(f"[manual] does not take {', '.join(sorted(unknown))} (ask, confirm, auto)")
        known = {ch.key: ch for ch in channels}
        for ch in channels:
            if ch.key not in self.lines:
                problems.append(f"{ch}: {ch.key} is not in [interfaces]")
        places: dict[Any, str] = {}
        for key, line in self.lines.items():
            ch = known.get(key)
            if ch is None:
                problems.append(f"{key}: the project has no such channel")
                continue
            try:
                kind = find_via(line["via"], self.root)
            except StationError as error:
                problems.append(f"{key}: {error}")
                continue
            settings = {k: v for k, v in line.items() if k != "via"}
            if kind.keys is not None:
                unknown = set(settings) - kind.keys
                if unknown:
                    problems.append(f"{key}: {kind.name} does not take {', '.join(sorted(unknown))} "
                                    f"(it takes: {', '.join(sorted(kind.keys)) or 'nothing'})")
                    continue
            if kind.links is not None and ch.link not in kind.links:
                problems.append(f"{key}: {kind.name} carries {', '.join(sorted(x.value for x in kind.links))}, "
                                f"not {ch.link}")
                continue
            if kind.check is not None:
                found = kind.check(ch, settings)
                problems += [f"{key}: {p}" for p in found]
                if found:
                    continue
            if kind.place is not None:
                place = kind.place(ch, settings)
                if place in places:
                    problems.append(f"{key}: the same {kind.name} place as {places[place]} ({_place(place)})")
                else:
                    places[place] = key
        if problems:
            raise StationError(self._message(problems))

    def adapters(self, channels: Iterable[Channel], bench=None) -> dict[str, Adapter]:
        """One adapter per via (named by it), carrying the channels of its lines (check() first)."""
        channels = list(channels)
        self.check(channels)
        built = {}
        for name in dict.fromkeys(self.lines[ch.key]["via"] for ch in channels):
            built[name] = find_via(name, self.root).build(self.lines_via(name, channels), self, bench)
        return built

    def _message(self, problems: list[str]) -> str:
        return f"station {self.path or self.name}:\n  " + "\n  ".join(problems)


def channels_of(projects: Iterable[type]) -> list[Channel]:
    """Channels the message classes of the projects name (_channel), in definition order."""
    found = []
    for project in projects:
        for klass in _subclasses(project):
            channel = vars(klass).get("_channel")
            if channel is not None and channel not in found:
                found.append(channel)
    return found


# ---------------------------------------------------------------- helpers

def _subclasses(cls):
    yield cls
    for sub in cls.__subclasses__():
        yield from _subclasses(sub)


def _place(place) -> str:
    return " ".join(str(p) for p in place[1:] if p is not None)


def _entries(table: dict):
    """("rs422.p1", value) pairs of [interfaces], written "rs422.p1" = ... or [interfaces.rs422] p1 = ..."""
    for name, value in table.items():
        if isinstance(value, dict) and "via" not in value and value and all(isinstance(v, dict) for v in value.values()):
            for port, inner in value.items():
                yield f"{name}.{port}", inner
        else:
            yield str(name), value


def read_toml(path: Path) -> dict:
    try:
        import tomllib
    except ImportError:                                     # Python < 3.11
        try:
            import tomli as tomllib
        except ImportError:
            raise StationError("station files need tomli on Python 3.10 (pip install tomli)") from None
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as error:
        raise StationError(f"{path}: {error}") from None


def merge(base: dict, over: dict) -> dict:
    merged = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged
