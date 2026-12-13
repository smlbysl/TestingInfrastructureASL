"""Station: which adapter carries each logical interface of the project, and the tool that sets a station up.

    stations/<name>.toml        one line per interface: "rs422.p1" = { via = "httpcom", com = "COM3", ... }
    via = ...                   a kind of station/vias/ (serial, udp, httpcom, sim; a new file adds one) or
                                "module:Class" of an adapter outside the library (station/via.py)
    Station.load("lab2")        the file (file.py); Bench.open() builds the adapters from it
    asl-station status|check|apply lab2      the tool (tool.py); the same: check("lab2"), apply("lab2")
"""

__author__ = "İsmail Baysal"

from asl_testing.station.errors import StationError
from asl_testing.station.file import Station, channels_of, find_root, import_object, stations_folder
from asl_testing.station.httpcom import HttpComSide, IniFormat, IniLine, Service, SimpleIni
from asl_testing.station.tool import Item, apply, check, main, ready, status
from asl_testing.station.via import Via, find_via, load_builtin, via

__all__ = ["Station", "StationError", "channels_of", "find_root", "import_object", "stations_folder",
           "HttpComSide", "IniFormat", "IniLine", "Service", "SimpleIni", "Item", "apply", "check", "main",
           "ready", "status", "VIAS", "Via", "find_via", "load_builtin", "via"]


def __getattr__(name: str):
    if name == "VIAS":                      # the registered vias (built-ins loaded)
        return load_builtin()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
