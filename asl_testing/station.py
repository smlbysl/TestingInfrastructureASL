"""Station file: which driver carries each logical interface of the project, and the addresses of the station.

A channel keeps only its logical interface: link (line type) + interface number, e.g. Rs422Channel(0) or
Channel(link=Link.RS485, interface=1), like CAN1 in CANoe; it has no port, IP or baud rate. The station file says
what each interface is on this station, so the same project definitions run with HttpCom, a USB Moxa or UDP:

    # stations/lab2.toml   (pytest --station=lab2, or ASL_STATION=lab2)
    bench = "lab"                               # the Bench class of the station (when --bench is not given)

    [services.httpcom]                          # addresses of services
    host = "192.168.1.10"
    port = 8080

    [psu]                                       # power supply, if there is one
    address = "TCPIP::10.0.0.5"

    [interfaces]                                # "link.interface" -> driver and its settings
    "rs422.0"    = { port = "COM5", baudrate = 115200 }                 # serial link: driver "serial"
    "rs485.1"    = { serial = "TA1234", index = 2, baudrate = 460800 }  # Moxa found by serial number
    "ethernet.1" = { local = "0.0.0.0:5001", remote = "192.168.1.50:5000" }   # ethernet: driver "udp"
    # on a station with HttpCom:  "ethernet.1" = "httpcom"

The driver is given with driver = "..." or follows from the link (rs232 / rs422 / rs485: serial, ethernet: udp;
mil1553 has no default). stations/local.toml (not in the repository) is laid over the selected file: values of
this computer (COM numbers, addresses). Drivers: httpcom (the bench makes the adapter: Bench.create_httpcom),
serial (SerialAdapter), udp (UdpAdapter), sim (FakeHttpComAdapter); interfaces of one driver share one adapter,
several drivers are put in an AdapterSet by the bench. A new driver: @driver("can", keys=...).

check(channels) runs before anything is opened: a channel with no interface in the file, an interface the
project does not have, an unknown link, driver or setting -> StationError listing every problem.
"""

__author__ = "İsmail Baysal"

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel, Link

LINKS = [link.value for link in Link]
DEFAULT_DRIVERS = {"rs232": "serial", "rs422": "serial", "rs485": "serial", "ethernet": "udp"}


class StationError(Exception):
    """The station file is missing, unreadable or does not fit the project."""


@dataclass(frozen=True)
class Driver:
    name: str
    build: Callable[[dict, "Station", Any], Adapter]     # ({channel: settings}, station, bench) -> adapter
    keys: frozenset                                      # settings it takes
    check: Optional[Callable[[dict], Optional[str]]] = None   # settings -> problem or None


DRIVERS: dict[str, Driver] = {}


def driver(name: str, keys: Iterable[str] = (), check=None):
    """Registers the builder of a driver: build({channel: settings}, station, bench) -> Adapter."""
    def register(build):
        DRIVERS[name] = Driver(name, build, frozenset(keys), check)
        return build
    return register


def stations_folder() -> Path:
    """Folder of the station files: ASL_STATIONS, or ./stations."""
    return Path(os.environ.get("ASL_STATIONS", "stations"))


class Station:
    def __init__(self, name: str, data: dict, path: Optional[Path] = None):
        self.name = name
        self.data = data
        self.path = path
        self.interfaces: dict[tuple[str, int], dict] = {}
        problems = []
        for name, value in _entries(data.get("interfaces") or {}):
            link, _, number = name.partition(".")
            if link not in LINKS:
                problems.append(f"interface {name}: unknown link {link!r} (links: {', '.join(LINKS)})")
                continue
            if not number.isdigit():
                problems.append(f"interface {name}: \"link.number\" expected, e.g. \"rs422.0\"")
                continue
            settings = {"driver": value} if isinstance(value, str) else dict(value)
            settings.setdefault("driver", DEFAULT_DRIVERS.get(link))
            self.interfaces[(link, int(number))] = settings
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
    def services(self) -> dict[str, dict]:
        """Addresses of services: station.services["httpcom"]["host"]."""
        return self.data.get("services") or {}

    @property
    def psu(self) -> Optional[dict]:
        """Settings of the power supply, or None."""
        return self.data.get("psu")

    def interface(self, channel: Channel) -> dict:
        """Driver and settings of a channel's interface."""
        try:
            return self.interfaces[channel.key]
        except KeyError:
            raise StationError(f"station {self.name}: {channel} ({_key(channel.key)}) has no interface") from None

    # ---------------------------------------------------------------- check and adapters

    def check(self, channels: Iterable[Channel]) -> None:
        """Every channel has an interface, every interface a channel, drivers and settings are known."""
        channels = list(channels)
        problems = []
        keys = {ch.key: ch for ch in channels}
        for ch in channels:
            if ch.key not in self.interfaces:
                problems.append(f"{ch}: interface {_key(ch.key)} is not in the station file")
        for key, settings in self.interfaces.items():
            where = f"interface {_key(key)}"
            if key not in keys:
                problems.append(f"{where}: the project has no such channel")
                continue
            name = settings.get("driver")
            drv = DRIVERS.get(name)
            if name is None:
                problems.append(f"{where}: no driver given (driver = \"httpcom\" ...)")
                continue
            if drv is None:
                problems.append(f"{where}: unknown driver {name!r} (drivers: {', '.join(sorted(DRIVERS))})")
                continue
            unknown = set(settings) - {"driver"} - drv.keys
            if unknown:
                problems.append(f"{where}: {name} does not take {', '.join(sorted(unknown))}")
            elif drv.check is not None:
                problem = drv.check(settings)
                if problem:
                    problems.append(f"{where}: {problem}")
        if problems:
            raise StationError(self._message(problems))

    def adapters(self, channels: Iterable[Channel], bench=None) -> dict[str, Adapter]:
        """One adapter per driver, carrying the channels of its interfaces (check() first)."""
        channels = list(channels)
        self.check(channels)
        groups: dict[str, dict[Channel, dict]] = {}
        for ch in channels:
            settings = self.interfaces[ch.key]
            groups.setdefault(settings["driver"], {})[ch] = {k: v for k, v in settings.items() if k != "driver"}
        return {name: DRIVERS[name].build(group, self, bench) for name, group in groups.items()}

    def _message(self, problems: list[str]) -> str:
        source = self.path or self.name
        return f"station {source}:\n  " + "\n  ".join(problems)


# ---------------------------------------------------------------- drivers

SERIAL_KEYS = ("port", "serial", "index", "baudrate", "bytesize", "parity", "stopbits")


def _check_serial(settings: dict) -> Optional[str]:
    if "port" not in settings and "serial" not in settings:
        return "serial needs port (\"COM5\") or serial (serial number of the USB adapter)"
    return None


@driver("serial", keys=SERIAL_KEYS, check=_check_serial)
def _serial(group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.link import SerialAdapter, SerialPort
    return SerialAdapter({ch: SerialPort(**settings) for ch, settings in group.items()})


def _check_udp(settings: dict) -> Optional[str]:
    for name in ("local", "remote"):
        if name not in settings:
            return f"udp needs {name} (\"ip:port\")"
        try:
            _address(settings[name])
        except ValueError as error:
            return str(error)
    return None


@driver("udp", keys=("local", "remote"), check=_check_udp)
def _udp(group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.link import Udp, UdpAdapter
    return UdpAdapter({ch: Udp(_address(s["local"]), _address(s["remote"])) for ch, s in group.items()})


@driver("sim")
def _sim(group: dict, station: Station, bench) -> Adapter:
    from asl_testing.adapter.httpcom.fake import FakeHttpComAdapter
    return FakeHttpComAdapter(channels=list(group))


@driver("httpcom")
def _httpcom(group: dict, station: Station, bench) -> Adapter:
    if bench is None:
        raise StationError("driver httpcom: the bench makes the HttpCom adapter (Bench.create_httpcom)")
    return bench.create_httpcom(list(group), station.services.get("httpcom", {}))


# ---------------------------------------------------------------- helpers

def _address(text: str) -> tuple[str, int]:
    host, sep, port = str(text).rpartition(":")
    if not sep or not port.isdigit():
        raise ValueError(f"address {text!r}: \"ip:port\" expected")
    return host, int(port)


def _key(key: tuple[str, int]) -> str:
    return f"{key[0]}.{key[1]}"


def _entries(table: dict, prefix: str = ""):
    """("rs422.0", value) pairs of [interfaces], whether written "rs422.0" = ... or [interfaces.rs422] 0 = ..."""
    for name, value in table.items():
        full = f"{prefix}.{name}" if prefix else str(name)
        if isinstance(value, dict) and not prefix and "." not in str(name) and not _is_settings(value):
            yield from _entries(value, full)
        else:
            yield full, value


def _is_settings(value: dict) -> bool:
    return not all(str(k).isdigit() for k in value)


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
