"""The HttpCom side of a station: its service, its INI file and its client, as the station tool uses them.

    [httpcom]
    url        = "http://127.0.0.1:8080"       # the service answers here when it runs
    start      = "C:/HttpCom/HttpCom.exe"      # command that starts it (or "sc start HttpCom")
    stop       = "taskkill /IM HttpCom.exe /F" # command that stops it (restart after an INI change)
    ready_timeout = 30                         # seconds to wait for it after a start
    ini        = "C:/HttpCom/config/httpcom.ini"   # a relative path is relative to the project root
    ini_format = "dev.station_tools:DevIni"    # optional: how the INI is read / written (default SimpleIni)
    client     = "dev.station_tools:make_client"   # optional: HttpClient(settings) for configs
    service    = "dev.station_tools:DevService"    # optional: another way to start / stop / ask

What asl_testing knows of the INI is only a neutral list of lines (IniLine: protocol, interface number, link and
the settings of the line in the station file). An IniFormat turns it into the sections of the real file and back.
The real INI format is not known here: write a small IniFormat for it (three methods); SimpleIni is an example
of a made-up format:

    [rs422.1]                   ; <HttpCom protocol>.<interface number>
    link = rs485
    com = COM3
    baudrate = 115200

Only the sections of the station's lines are compared and written; other sections of the file stay as they are.
"""

__author__ = "İsmail Baysal"

import configparser
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from asl_testing.channel.channel import Channel
from asl_testing.station.errors import StationError
from asl_testing.station.vias.httpcom import httpcom_number, httpcom_protocol


@dataclass(frozen=True)
class IniLine:
    """One line of the station file that goes through HttpCom, as the INI needs it."""
    name: str                       # logical name: "rs422.p1"
    protocol: str                   # HttpCom protocol: "ethernet", "rs422", "mil1553"
    interface: int                  # HttpCom interface number
    link: str                       # line type: "rs485" ...
    settings: dict = field(default_factory=dict)    # com, baudrate, ip, port ... (no via, config, interface)


Sections = dict[str, dict[str, str]]


class IniFormat:
    """How the HttpCom INI is written. Write one for the real file; the station tool calls these three."""

    def sections(self, lines: list[IniLine]) -> Sections:
        """The sections (name -> key -> text) the lines need in the INI."""
        raise NotImplementedError

    def read(self, path: Path) -> Sections:
        """Sections of the INI file ({} if there is none)."""
        raise NotImplementedError

    def write(self, path: Path, sections: Sections) -> None:
        """Writes the whole file."""
        raise NotImplementedError


class SimpleIni(IniFormat):
    """A made-up INI format, as an example: one section per interface, [<protocol>.<number>], keys as written
    in the station file plus link. Replace it with the real one (ini_format = "module:Class")."""

    def sections(self, lines: list[IniLine]) -> Sections:
        return {f"{line.protocol}.{line.interface}": {"link": line.link, **{k: _text(v) for k, v in line.settings.items()}}
                for line in lines}

    def read(self, path: Path) -> Sections:
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str                    # keys keep their case
        if Path(path).is_file():
            parser.read(path, encoding="utf-8")
        return {name: dict(parser[name]) for name in parser.sections()}

    def write(self, path: Path, sections: Sections) -> None:
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        for name, keys in sections.items():
            parser[name] = keys
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            parser.write(f)


ASL_DIR = Path(__file__).resolve().parents[1]                       # the installed asl_testing package
SERVICE_DIR = ASL_DIR / "adapter" / "httpcom" / "service"            # the embedded HttpCom service
PATH_KEYS = ("ini", "start", "stop")


def embedded_defaults() -> dict:
    """[httpcom] defaults of the embedded service (adapter/httpcom/service/defaults.toml; {} without)."""
    path = SERVICE_DIR / "defaults.toml"
    if not path.is_file():
        return {}
    from asl_testing.station.file import read_toml
    return read_toml(path)


def expand(text: str) -> str:
    """{asl} -> the folder of the installed asl_testing package."""
    return text.replace("{asl}", ASL_DIR.as_posix()) if isinstance(text, str) else text


def resolve_path(text: str, root: Optional[Path]) -> Path:
    """A path of [httpcom]: {asl} expanded; a relative path is relative to the project root."""
    path = Path(expand(text))
    return path if path.is_absolute() or root is None else root / path


def _detached() -> dict:
    """Popen arguments for a program that keeps running alone: no console of ours, no shared output (a test
    run or asl station apply may end while the HttpCom exe goes on)."""
    found = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        found["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        found["start_new_session"] = True
    return found


class Service:
    """How the HttpCom service is asked, started and stopped. The default runs commands and asks the url.

    Paths are relative to the project root (the folder of pyproject.toml), not to the current folder: the
    service can be in the same repository, e.g. start = "tools/httpcom/HttpCom.exe --port 8080". The program of
    start / stop is made absolute if it exists under the root, and the command runs in the root folder."""

    root: Optional[Path] = None                     # project root (set by HttpComSide)

    def __init__(self, settings: dict, root: Optional[Path] = None):
        self.settings = settings
        self.url = settings.get("url")
        self.root = root

    def command(self, text: str) -> list[str]:
        """A start / stop command as a list: {asl} expanded; a relative program found under the root becomes
        absolute."""
        text = expand(text)
        parts = shlex.split(text, posix=False) if "\\" in text else shlex.split(text)
        if parts and self.root is not None:
            program = Path(parts[0].strip('"'))
            if not program.is_absolute() and (self.root / program).exists():
                parts[0] = str((self.root / program).resolve())
        return parts

    def program(self, key: str = "start") -> Optional[Path]:
        """The program of the start (stop) command as it will run (None without a command)."""
        text = self.settings.get(key)
        return Path(self.command(text)[0].strip('"')) if text else None

    def _cwd(self) -> Optional[str]:
        return str(self.root) if self.root is not None else None

    def running(self) -> bool:
        """True if the service answers at url (any HTTP answer counts)."""
        if not self.url:
            return False
        try:
            urllib.request.urlopen(self.url, timeout=2.0).close()
        except urllib.error.HTTPError:
            return True                             # it answered, with an error status
        except (urllib.error.URLError, OSError, ValueError):
            return False
        return True

    def start(self) -> None:
        command = self.settings.get("start")
        if not command:
            raise StationError("[httpcom] start is not given: cannot start the service")
        parts = self.command(command)
        program = Path(parts[0].strip('"'))
        if (program.is_absolute() or "/" in parts[0] or "\\" in parts[0]) and not program.exists():
            raise StationError(f"HttpCom program not found: {program} ([httpcom] start = {command!r}; the embedded "
                               f"service goes to {SERVICE_DIR}, see its README.md)")
        subprocess.Popen(parts, cwd=self._cwd(), **_detached())       # runs on after this process (exe mode)

    def stop(self) -> None:
        command = self.settings.get("stop")
        if not command:
            raise StationError("[httpcom] stop is not given: cannot restart the service after an INI change")
        subprocess.run(self.command(command), cwd=self._cwd(), check=False)

    def restart(self) -> None:
        self.stop()
        deadline = time.monotonic() + 10
        while self.running() and time.monotonic() < deadline:
            time.sleep(0.2)
        self.start()

    def wait_ready(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.running():
                return True
            time.sleep(0.5)
        return self.running()


class HttpComSide:
    """The HttpCom of a station: service, INI and (optional) client, made from [httpcom] of the station file."""

    def __init__(self, station, channels: Iterable[Channel]):
        self.station = station
        self.settings = station.httpcom
        self.channels = [ch for ch in channels if station.lines.get(ch.key, {}).get("via") == "httpcom"]
        service = self.settings.get("service")
        self.service: Service = station.import_(service)(self.settings) if service else Service(self.settings)
        if getattr(self.service, "root", None) is None:
            self.service.root = station.root                # relative paths of start / stop: project root
        fmt = self.settings.get("ini_format")
        self.ini_format: IniFormat = station.import_(fmt)() if fmt else SimpleIni()
        ini = self.settings.get("ini")
        self.ini_path: Optional[Path] = None if not ini else resolve_path(ini, station.root)

    def paths(self) -> list[str]:
        """What the [httpcom] keys are as used: value and where it comes from (embedded / station file)."""
        own = self.station.data.get("httpcom") or {}
        found = []
        for key in ("url", "ini", "start", "stop", "ini_format", "client"):
            value = self.settings.get(key)
            if value is None:
                continue
            where = "station" if key in own else "embedded"
            shown = str(self.ini_path) if key == "ini" else (
                " ".join(self.service.command(value)) if key in ("start", "stop") else value)
            found.append(f"{key} = {shown} ({where})")
        return found

    @property
    def used(self) -> bool:
        """True if a line of the station goes through HttpCom."""
        return bool(self.channels)

    def ini_lines(self) -> list[IniLine]:
        lines = []
        for ch in self.channels:
            line = self.station.settings(ch)
            settings = {k: v for k, v in line.items() if k not in ("config", "interface")}
            lines.append(IniLine(ch.key, httpcom_protocol(ch), httpcom_number(ch, line), ch.link.value, settings))
        return lines

    def ini_wanted(self) -> Sections:
        return self.ini_format.sections(self.ini_lines())

    def ini_differences(self) -> list[str]:
        """What the INI file lacks or has otherwise ([] if in sync or no INI is given)."""
        if self.ini_path is None:
            return []
        have = self.ini_format.read(self.ini_path)
        found = []
        for name, keys in self.ini_wanted().items():
            if name not in have:
                found.append(f"INI [{name}] missing")
                continue
            for key, value in keys.items():
                if have[name].get(key) != value:
                    found.append(f"INI [{name}] {key} = {have[name].get(key)!r}, wanted {value!r}")
        return found

    def write_ini(self) -> None:
        have = self.ini_format.read(self.ini_path)
        for name, keys in self.ini_wanted().items():
            have[name] = {**have.get(name, {}), **keys}
        self.ini_format.write(self.ini_path, have)

    def adapter(self):
        """An HttpCom adapter for config calls (not opened), or None without client = "..."."""
        spec = self.settings.get("client")
        if not spec:
            return None
        from asl_testing.adapter.httpcom.real import RealHttpComAdapter
        client = self.station.import_(spec)(self.settings)
        return RealHttpComAdapter(client, channels=self.channels,
                                  interfaces=self.station.httpcom_interfaces(self.channels))


def _text(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
