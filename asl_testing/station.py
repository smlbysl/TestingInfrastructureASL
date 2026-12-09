"""Station file: the adapters of a station and which adapter carries each logical interface of the project.

A channel keeps only its logical interface: link (line type) + interface number, e.g. Rs422Channel(0) or
Channel(link=Link.RS485, interface=1), like CAN1 in CANoe. The station file has two parts:

    [adapters.<name>]   an adapter of the station: its type and the settings of that type (address, device,
                        line settings); [adapters.<name>.ports] names its local ports / lines
    [interfaces]        logical interface -> adapter name (and its port); nothing of the adapter's own settings

so another adapter (another serial converter instead of the Moxa) changes only its [adapters] section:

    # stations/lab2.toml   (pytest --station=lab2, or ASL_STATION=lab2)
    bench = "lab2"                              # the Bench class of the station (when --bench is not given)

    [adapters.moxa1]                            # USB Moxa, found by its serial number
    type = "serial"
    serial = "TA1234"
    baudrate = 115200                           # default of its ports
    [adapters.moxa1.ports]                      # each port: its own place, line type and settings
    p1 = { index = 1, mode = "rs422" }
    p2 = { index = 2, mode = "rs485", baudrate = 460800, parity = "E" }

    [adapters.net]                              # UDP
    type = "udp"
    local = "0.0.0.0:5001"
    remote = "192.168.1.50:5000"

    [adapters.httpcom]                          # HttpCom: the bench makes it (Bench.create_httpcom)
    type = "httpcom"
    host = "192.168.1.10"
    port = 8080

    [psu]                                       # power supply, if there is one
    address = "TCPIP::10.0.0.5"

    [interfaces]
    "rs422.0"    = { adapter = "moxa1", port = "p1" }
    "rs485.1"    = { adapter = "moxa1", port = "p2" }
    "ethernet.1" = "net"
    "rs422.2"    = "httpcom"

A port takes the settings of its adapter section and overrides them. mode = "rs485" says what the port is set
to (in the Moxa driver); it is checked against the channel's link (an adapter type also says which links it
carries: serial rs232 / rs422 / rs485, udp ethernet). The line mode itself is set in the converter, not here.
On HttpCom the interface number is HttpCom's interface number; COM ports and line settings stay in HttpCom and
httpcom_config.py. Adapter types (ADAPTER_TYPES): serial
(SerialAdapter; one port per interface), udp (UdpAdapter; adapter-level local / remote for one interface, ports
for several), httpcom (Bench.create_httpcom), sim (FakeHttpComAdapter). A new type is one registration:
@adapter_type("can", keys=..., port_keys=...). stations/local.toml (not in the repository) is laid over the
selected file: values of this computer (COM numbers, addresses).

check(channels) runs before anything is opened: a channel with no interface, an interface the project does not
have, an unknown adapter, type, port or setting, a missing setting, a port used twice -> StationError listing
every problem.
"""

__author__ = "İsmail Baysal"

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel, Link

LINKS = [link.value for link in Link]


class StationError(Exception):
    """The station file is missing, unreadable or does not fit the project."""


@dataclass(frozen=True)
class AdapterType:
    name: str
    build: Callable[..., Adapter]           # (name, settings, {channel: port settings}, station, bench) -> Adapter
    keys: Optional[frozenset]               # settings of the adapter section and its ports (None: any)
    ports: str                              # "required": every interface names a port; "optional"; "none"
    check: Optional[Callable[[dict], Optional[str]]] = None     # settings of one interface -> problem or None
    links: Optional[frozenset] = None       # links it carries (None: any)


ADAPTER_TYPES: dict[str, AdapterType] = {}


def adapter_type(name: str, keys: Optional[Iterable[str]] = (), ports: str = "none", check=None,
                 links: Optional[Iterable[Link]] = None):
    """Registers an adapter type: build(name, settings, {channel: settings of its port}, station, bench)."""
    def register(build):
        ADAPTER_TYPES[name] = AdapterType(name, build, None if keys is None else frozenset(keys), ports, check,
                                          None if links is None else frozenset(Link(x) for x in links))
        return build
    return register


def stations_folder() -> Path:
    """Folder of the station files: ASL_STATIONS, or ./stations."""
    return Path(os.environ.get("ASL_STATIONS", "stations"))


@dataclass(frozen=True)
class Route:
    """Where an interface goes: adapter name and port name (None: the adapter itself)."""
    adapter: str
    port: Optional[str] = None


class Station:
    def __init__(self, name: str, data: dict, path: Optional[Path] = None):
        self.name = name
        self.data = data
        self.path = path
        self.routes: dict[tuple[str, int], Route] = {}
        problems = []
        for entry, value in _entries(data.get("interfaces") or {}):
            link, _, number = entry.partition(".")
            if link not in LINKS:
                problems.append(f"interface {entry}: unknown link {link!r} (links: {', '.join(LINKS)})")
            elif not number.isdigit():
                problems.append(f"interface {entry}: \"link.number\" expected, e.g. \"rs422.0\"")
            elif isinstance(value, str):
                self.routes[(link, int(number))] = Route(value)
            elif isinstance(value, dict) and set(value) <= {"adapter", "port"} and "adapter" in value:
                self.routes[(link, int(number))] = Route(value["adapter"], value.get("port"))
            else:
                problems.append(f"interface {entry}: \"adapter\" or {{ adapter = ..., port = ... }} expected")
        if problems:
            raise StationError(self._message(problems))

    # ---------------------------------------------------------------- loading

    @classmethod
    def load(cls, name: str, folder: Optional[Path] = None) -> "Station":
        """stations/<name>.toml with stations/local.toml laid over it."""
        folder = Path(folder) if folder is not None else stations_folder()
        path = folder / f"{name}.toml"
        if not path.is_file():
            known = sorted(p.stem for p in folder.glob("*.toml") if p.stem != "local")
            raise StationError(f"no station file {path} (stations: {', '.join(known) or 'none'})")
        data = _read(path)
        local = folder / "local.toml"
        if local.is_file():
            data = _merge(data, _read(local))
        return cls(name, data, path)

    # ---------------------------------------------------------------- what the file says

    @property
    def bench(self) -> Optional[str]:
        """Name of the Bench class of the station, if the file gives one."""
        return self.data.get("bench")

    @property
    def adapters_section(self) -> dict[str, dict]:
        return self.data.get("adapters") or {}

    def adapter_settings(self, name: str) -> dict:
        """Settings of an adapter section (without type and ports): station.adapter_settings("httpcom")["host"]."""
        return {k: v for k, v in self.adapters_section.get(name, {}).items() if k not in ("type", "ports")}

    @property
    def psu(self) -> Optional[dict]:
        """Settings of the power supply, or None."""
        return self.data.get("psu")

    def route(self, channel: Channel) -> Route:
        """Adapter (and port) of a channel's interface."""
        try:
            return self.routes[channel.key]
        except KeyError:
            raise StationError(f"station {self.name}: {channel} ({_key(channel.key)}) has no interface") from None

    def settings_of(self, channel: Channel) -> dict:
        """Settings of the channel's port: its adapter section, overridden by the port."""
        route = self.route(channel)
        section = self.adapters_section.get(route.adapter, {})
        port = (section.get("ports") or {}).get(route.port, {}) if route.port else {}
        return {**self.adapter_settings(route.adapter), **port}

    # ---------------------------------------------------------------- check and adapters

    def check(self, channels: Iterable[Channel]) -> None:
        """Every channel has an interface, every interface a channel, adapters, types, ports and settings fit."""
        channels = list(channels)
        problems = []
        keys = {ch.key: ch for ch in channels}
        for ch in channels:
            if ch.key not in self.routes:
                problems.append(f"{ch}: interface {_key(ch.key)} is not in [interfaces]")
        for name, section in self.adapters_section.items():
            problems += self._check_adapter(name, section)
        used: dict[tuple[str, str], str] = {}
        for key, route in self.routes.items():
            where = f"interface {_key(key)}"
            if key not in keys:
                problems.append(f"{where}: the project has no such channel")
                continue
            section = self.adapters_section.get(route.adapter)
            if section is None:
                problems.append(f"{where}: no adapter {route.adapter!r} in [adapters] "
                                f"(adapters: {', '.join(self.adapters_section) or 'none'})")
                continue
            kind = ADAPTER_TYPES.get(section.get("type"))
            if kind is None:
                continue                                        # reported with the adapter
            ports = section.get("ports") or {}
            if route.port is None:
                if kind.ports == "required":
                    problems.append(f"{where}: adapter {route.adapter} ({kind.name}) needs a port "
                                    f"({{ adapter = \"{route.adapter}\", port = ... }})")
                    continue
            elif kind.ports == "none":
                problems.append(f"{where}: adapter {route.adapter} ({kind.name}) has no ports")
                continue
            elif route.port not in ports:
                problems.append(f"{where}: adapter {route.adapter} has no port {route.port!r} "
                                f"(ports: {', '.join(ports) or 'none'})")
                continue
            place = (route.adapter, route.port or "")
            single = route.port is not None or kind.ports == "optional"    # a port, or the one line of the adapter
            if single and place in used:
                problems.append(f"{where}: {route.adapter}{'.' + route.port if route.port else ''} is already "
                                f"used by {used[place]}; one port is one interface")
                continue
            if single:
                used[place] = _key(key)
            link = keys[key].link
            if kind.links is not None and link not in kind.links:
                problems.append(f"{where}: adapter {route.adapter} ({kind.name}) carries "
                                f"{', '.join(sorted(x.value for x in kind.links))}, not {link}")
                continue
            mode = self._settings(route).get("mode")
            if mode is not None and mode != link.value:
                problems.append(f"{where}: port {route.adapter}.{route.port} is set to {mode}, the channel is {link}")
                continue
            if kind.check is not None:
                problem = kind.check(self._settings(route))
                if problem:
                    problems.append(f"{where}: {problem}")
        if problems:
            raise StationError(self._message(problems))

    def adapters(self, channels: Iterable[Channel], bench=None) -> dict[str, Adapter]:
        """The adapters that carry the channels, by the names of their sections (check() first)."""
        channels = list(channels)
        self.check(channels)
        groups: dict[str, dict[Channel, dict]] = {}
        for ch in channels:
            groups.setdefault(self.routes[ch.key].adapter, {})[ch] = self.settings_of(ch)
        built = {}
        for name, group in groups.items():
            kind = ADAPTER_TYPES[self.adapters_section[name]["type"]]
            built[name] = kind.build(name, self.adapter_settings(name), group, self, bench)
        return built

    def _check_adapter(self, name: str, section) -> list[str]:
        where = f"adapter {name}"
        if not isinstance(section, dict):
            return [f"{where}: a table expected"]
        kind = ADAPTER_TYPES.get(section.get("type"))
        if kind is None:
            return [f"{where}: unknown type {section.get('type')!r} (types: {', '.join(sorted(ADAPTER_TYPES))})"]
        problems = []
        if kind.keys is not None:
            unknown = set(section) - {"type", "ports"} - kind.keys
            if unknown:
                problems.append(f"{where}: {kind.name} does not take {', '.join(sorted(unknown))}")
            for port, settings in (section.get("ports") or {}).items():
                unknown = set(settings) - kind.keys
                if unknown:
                    problems.append(f"{where} port {port}: {kind.name} does not take {', '.join(sorted(unknown))}")
        if section.get("ports") and kind.ports == "none":
            problems.append(f"{where}: {kind.name} has no ports")
        return problems

    def _settings(self, route: Route) -> dict:
        section = self.adapters_section.get(route.adapter, {})
        port = (section.get("ports") or {}).get(route.port, {}) if route.port else {}
        return {**self.adapter_settings(route.adapter), **port}

    def _message(self, problems: list[str]) -> str:
        return f"station {self.path or self.name}:\n  " + "\n  ".join(problems)


# ---------------------------------------------------------------- adapter types

SERIAL_KEYS = ("port", "serial", "index", "baudrate", "bytesize", "parity", "stopbits",
               "mode")      # mode: line type the port is set to (rs232 / rs422 / rs485), checked against the channel


def _check_serial(settings: dict) -> Optional[str]:
    if "port" not in settings and "serial" not in settings:
        return "serial needs port (\"COM5\") or serial (serial number of the USB adapter) with index"
    return None


@adapter_type("serial", keys=SERIAL_KEYS, ports="required", check=_check_serial,
              links=(Link.RS232, Link.RS422, Link.RS485))
def _serial(name: str, settings: dict, group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.link import SerialAdapter, SerialPort
    return SerialAdapter({ch: SerialPort(**{k: v for k, v in port.items() if k != "mode"})
                          for ch, port in group.items()})


def _check_udp(settings: dict) -> Optional[str]:
    for key in ("local", "remote"):
        if key not in settings:
            return f"udp needs {key} (\"ip:port\")"
        try:
            _address(settings[key])
        except ValueError as error:
            return str(error)
    return None


@adapter_type("udp", keys=("local", "remote"), ports="optional", check=_check_udp, links=(Link.ETHERNET,))
def _udp(name: str, settings: dict, group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.link import Udp, UdpAdapter
    return UdpAdapter({ch: Udp(_address(p["local"]), _address(p["remote"])) for ch, p in group.items()})


@adapter_type("sim")
def _sim(name: str, settings: dict, group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.httpcom.fake import FakeHttpComAdapter
    return FakeHttpComAdapter(channels=list(group))


@adapter_type("httpcom", keys=None)
def _httpcom(name: str, settings: dict, group: dict, station: Station, bench) -> Adapter:
    if bench is None:
        raise StationError("adapter type httpcom: the bench makes the HttpCom adapter (Bench.create_httpcom)")
    return bench.create_httpcom(list(group), settings)


# ---------------------------------------------------------------- helpers

def _address(text: str) -> tuple[str, int]:
    host, sep, port = str(text).rpartition(":")
    if not sep or not port.isdigit():
        raise ValueError(f"address {text!r}: \"ip:port\" expected")
    return host, int(port)


def _key(key: tuple[str, int]) -> str:
    return f"{key[0]}.{key[1]}"


def _entries(table: dict):
    """("rs422.0", value) pairs of [interfaces], written "rs422.0" = ... or [interfaces.rs422] 0 = ..."""
    for name, value in table.items():
        if isinstance(value, dict) and value and all(str(k).isdigit() for k in value):
            for number, inner in value.items():
                yield f"{name}.{number}", inner
        else:
            yield str(name), value


def _read(path: Path) -> dict:
    try:
        import tomllib
    except ImportError:                                     # Python < 3.11
        try:
            import tomli as tomllib
        except ImportError:
            raise StationError("station files need Python 3.11+ (or pip install tomli)") from None
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as error:
        raise StationError(f"{path}: {error}") from None


def _merge(base: dict, over: dict) -> dict:
    merged = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged
