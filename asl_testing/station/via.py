"""What a line of a station file goes through (via = ...): its settings, their check, and the adapter it builds.

Built in (one file each in asl_testing/station/vias/):
    serial    a COM port of the PC or of a USB Moxa (pyserial)      com | serial + index, baudrate, bytesize,
                                                                    parity, stopbits
    udp       Ethernet straight from the PC                         ip, port (the device), local_port, local_ip
    httpcom   the HttpCom service                                   settings of the line in HttpCom (its INI:
                                                                    com, baudrate, ip, port ...), config = {...}
                                                                    (HttpCom config of the interface), interface
    sim       simulated HttpCom (FakeHttpComAdapter)                interface

A new kind of adapter is added without changing any other file of the library, in one of two ways:

1. In the library: one new file in asl_testing/station/vias/ (every file there is loaded by itself):

       # asl_testing/station/vias/usbcard.py
       @via("usbcard", keys=("device", "baudrate"), links=("rs422", "rs485"))
       class UsbCardAdapter(Adapter):
           def __init__(self, lines): ...           # lines: {Channel: settings of its line}

       "rs422.p3" = { via = "usbcard", device = "card0", baudrate = 115200 }

   @via also takes a function build(lines, station, bench) -> Adapter, or a class with
   from_station(lines, station, bench). check / place / status / apply are optional hooks (see Via).

2. Outside the library: the station file names the class (or a build function) itself, nothing is registered:

       "rs422.p3" = { via = "myproj.usbcard:UsbCardAdapter", device = "card0" }

   The class may say what a line takes with station_keys / station_links, and check_line(channel, line) /
   line_place(channel, line) / line_status(channel, line) / line_apply(channel, line, log); without them any
   setting and any link is taken. An object decorated with @via brings its registration along.

The adapters of a bench are named by the via of their lines (bench.adapters_by_name["serial"],
bench.adapters_by_name["myproj.usbcard:UsbCardAdapter"]).
"""

__author__ = "İsmail Baysal"

import importlib
import pkgutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel, Link


@dataclass(frozen=True)
class Via:
    name: str
    build: Callable[..., Adapter]           # ({channel: settings of its line}, station, bench) -> Adapter
    keys: Optional[frozenset]               # settings a line takes (None: any)
    links: Optional[frozenset]              # links it carries (None: any)
    check: Optional[Callable[[Channel, dict], list[str]]] = None    # (channel, line) -> problems
    place: Optional[Callable[[Channel, dict], object]] = None       # what a line takes; two lines: an error
    status: Optional[Callable[[Channel, dict], tuple]] = None       # asl station status: (ok, detail)
    apply: Optional[Callable[..., None]] = None                     # asl station apply: (channel, line, log)


_VIAS: dict[str, Via] = {}          # registered by name (@via)
_SPECS: dict[str, Via] = {}         # "module:Name" of station files, made once
_loaded = False


def via(name: str, keys: Optional[Iterable[str]] = (), links: Optional[Iterable] = None, check=None,
        place=None, status=None, apply=None):
    """Registers a kind of line. Decorates build(lines, station, bench) -> Adapter, or an Adapter class (made
    with from_station(lines, station, bench) if it has one, else with cls(lines)); lines: {Channel: settings}."""
    def register(obj):
        kind = Via(name, _builder(obj), None if keys is None else frozenset(keys),
                   None if links is None else frozenset(Link(x) for x in links), check, place, status, apply)
        _VIAS[name] = kind
        try:
            obj.__via__ = kind
        except (AttributeError, TypeError):
            pass
        return obj
    return register


def load_builtin() -> dict[str, Via]:
    """Imports every module of asl_testing/station/vias/ once (their @via registrations); the registered vias."""
    global _loaded
    if not _loaded:
        _loaded = True
        from asl_testing.station import vias as package
        for module in sorted(m.name for m in pkgutil.iter_modules(package.__path__) if not m.name.startswith("_")):
            importlib.import_module(f"{package.__name__}.{module}")
    return _VIAS


def find_via(name: str, root: Optional[Path] = None) -> Via:
    """The Via of a line's via = ...: a registered name, or "module:Name" (a class or a build function)."""
    from asl_testing.station.errors import StationError
    known = load_builtin()
    if name in known:
        return known[name]
    if not isinstance(name, str) or ":" not in name:
        raise StationError(f"unknown via {name!r} (via: {', '.join(sorted(known))}, or \"module:Class\")")
    if name not in _SPECS:
        from asl_testing.station.file import import_object
        _SPECS[name] = from_object(import_object(name, root), name)
    return _SPECS[name]


def from_object(obj: Any, name: str) -> Via:
    """Via of an object a station file names: its @via registration, or an Adapter class / a build function."""
    from asl_testing.station.errors import StationError
    if isinstance(obj, Via):
        return obj
    kind = getattr(obj, "__via__", None)
    if isinstance(kind, Via):
        return Via(name, kind.build, kind.keys, kind.links, kind.check, kind.place, kind.status, kind.apply)
    if isinstance(obj, type):
        if not (issubclass(obj, Adapter) or hasattr(obj, "from_station")):
            raise StationError(f"via {name}: {obj.__name__} is not an Adapter (nor has from_station)")
        keys = getattr(obj, "station_keys", None)
        links = getattr(obj, "station_links", None)
        return Via(name, _builder(obj), None if keys is None else frozenset(keys),
                   None if links is None else frozenset(Link(x) for x in links),
                   getattr(obj, "check_line", None), getattr(obj, "line_place", None),
                   getattr(obj, "line_status", None), getattr(obj, "line_apply", None))
    if callable(obj):
        return Via(name, obj, None, None)
    raise StationError(f"via {name}: an Adapter class or a build function expected, not {type(obj).__name__}")


def _builder(obj) -> Callable[..., Adapter]:
    if isinstance(obj, type):
        if hasattr(obj, "from_station"):
            return obj.from_station
        return lambda lines, station, bench: obj(lines)
    return obj


def __getattr__(name: str):
    if name == "VIAS":                      # the registered vias, built-ins loaded
        return load_builtin()
    if name in ("serial_port", "udp_settings", "httpcom_number", "httpcom_protocol", "config_type",
                "httpcom_config"):          # helpers of the built-in vias (their old place)
        module = "serial" if name == "serial_port" else "udp" if name == "udp_settings" else "httpcom"
        return getattr(importlib.import_module(f"asl_testing.station.vias.{module}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
