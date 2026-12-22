"""Station: a toml file that says which adapter carries each channel of a desk, and with which settings.

    # stations/lab1.toml
    [interfaces]
    "rs422.p0"    = { via = "httpcom", protocol = "rs422", interface = 0 }
    "ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }

    [httpcom]                                       # settings of the adapter of the via "httpcom" (RealUtsAdapter)
    poll_interval = 0.005

    adapters = Station.load("stations/lab1.toml").adapters(MyChannels)    # -> AdapterSet
    comm = Comm(adapters, [ProjectBase])

[interfaces]: one line per channel, by the channel's name; via names the adapter, the other keys are the line
of that channel (Adapter(lines)). A name that is not a channel of the ChannelSet is a ValueError.

[<via>]: one optional section per via. `class` = "module:name" says what builds the adapter (a built-in via has a
default); the other keys go to it as keyword arguments (manual, poll_interval, timeout, ...). It is called once
per via with the lines of its channels: build(lines, **settings) -> Adapter.

Built-in vias (VIAS): "sim" FakeUtsAdapter, "udp" UdpAdapter, "serial" SerialAdapter, "replay" ReplayAdapter (a
recorded traffic.csv, per test), "httpcom" RealUtsAdapter (the
real UTS; it makes its wrapper, starts UTS and writes its INI and configs itself: asl_testing/adapter/uts/real.py).
A new kind of adapter needs no change here: a section with its own via name and class. The settings an adapter
lists in path_settings (RealUtsAdapter: exe, ini) are paths; a relative one is taken from the station's folder.

[power]: optional, the power supply of the desk (asl_testing/bench/power.py, asl_testing/psu/): station.power()
gives its PsuPower, None without a [power] section.

variant: optional, which variant of the device the desk has (asl_testing/bench/variants.py); a plain line before the
first section:
    variant = "B"

[nodes]: optional, the simulated units of the desk (asl_testing/bench/node.py), name = "module:Class":
    [nodes]
    motor = "projects.example_project.nodes:MotorNode"
A real desk has no [nodes] (the real units answer); bench.node("motor") is then an error.

[dut]: optional, the class that follows the device under test (asl_testing/bench/dut.py):
    [dut]
    class = "projects.example_project.dut:MyDut"

The station only builds; what an adapter does when it opens (RealUtsAdapter: start UTS, INI, configs) is the
adapter's.
"""

__author__ = "İsmail Baysal"

import importlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Union

try:
    import tomllib
except ImportError:                                 # Python 3.10
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

from asl_testing.adapter.base import Adapter
from asl_testing.adapter.link import SerialAdapter, UdpAdapter
from asl_testing.adapter.replay import ReplayAdapter
from asl_testing.adapter.set import AdapterSet
from asl_testing.adapter.uts.fake import FakeUtsAdapter
from asl_testing.adapter.uts.real import RealUtsAdapter

VIAS: dict[str, Callable[..., Adapter]] = {
    "sim": FakeUtsAdapter,
    "udp": UdpAdapter,
    "serial": SerialAdapter,
    "httpcom": RealUtsAdapter,
    "replay": ReplayAdapter,
}


@dataclass
class Station:
    interfaces: dict[str, dict]                     # channel name -> {via, settings of the line}
    sections: dict[str, dict] = field(default_factory=dict)     # via -> {class?, settings of the adapter}
    path: Optional[Path] = None
    power_settings: Optional[dict] = None           # [power], None if the desk has no power supply
    nodes: dict[str, str] = field(default_factory=dict)        # [nodes] name -> "module:Class"
    dut: Optional[str] = None                       # [dut] class = "module:Class"
    variant: Optional[str] = None                   # variant = "B": a name of Bench(variants=...)

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Station":
        """Reads a station file."""
        if tomllib is None:
            raise ImportError("reading a station file needs Python 3.11, or on Python 3.10: pip install tomli")
        path = Path(path)
        with open(path, "rb") as file:
            data = tomllib.load(file)
        try:
            return cls.from_dict(data, path)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from None

    @classmethod
    def from_dict(cls, data: dict, path: Optional[Path] = None) -> "Station":
        """A station from the content of a station file (what tomllib returns)."""
        interfaces = data.get("interfaces")
        if not isinstance(interfaces, dict) or not interfaces:
            raise ValueError("a station needs [interfaces] with one line per channel")
        for name, line in interfaces.items():
            if not isinstance(line, dict) or not isinstance(line.get("via"), str):
                raise ValueError(f"interface {name!r}: a line is a table with via = \"...\"")
        sections = {}
        power = data.get("power")
        if power is not None and not isinstance(power, dict):
            raise ValueError("[power] is a section")
        nodes = data.get("nodes", {})
        if not isinstance(nodes, dict) or not all(isinstance(v, str) for v in nodes.values()):
            raise ValueError('[nodes]: one line per node, name = "module:Class"')
        dut = data.get("dut")
        if dut is not None and (not isinstance(dut, dict) or not isinstance(dut.get("class"), str) or len(dut) != 1):
            raise ValueError('[dut]: class = "module:Class"')
        variant = data.get("variant")
        if variant is not None and (not isinstance(variant, str) or not variant):
            raise ValueError('variant: the name of a variant, variant = "A"')
        for key, value in data.items():
            if key in ("interfaces", "power", "nodes", "dut", "variant"):
                continue
            if not isinstance(value, dict):
                raise ValueError(f"{key!r}: only variant, [interfaces], [power], [nodes], [dut] and one section "
                                 f"per via, e.g. [httpcom]")
            sections[key] = dict(value)
        return cls(dict(interfaces), sections, path, dict(power) if power is not None else None,
                   dict(nodes), dut["class"] if dut is not None else None, variant)

    def adapters(self, channels) -> AdapterSet:
        """Builds one adapter per via with the lines of its channels; returns them as an AdapterSet.

        channels: the ChannelSet of the project; every name in [interfaces] must be one of its channels.
        """
        by_name = {channel.name: channel for channel in channels.all()}
        groups: dict[str, dict] = {}                # via -> {channel: line}, in the order of the file
        for name, line in self.interfaces.items():
            if name not in by_name:
                raise ValueError(f"interface {name!r} is not a channel of {channels.__name__} "
                                 f"(channels: {', '.join(by_name)})")
            settings = {key: value for key, value in line.items() if key != "via"}
            groups.setdefault(line["via"], {})[by_name[name]] = settings
        built = []
        for via, lines in groups.items():
            section = dict(self.sections.get(via, {}))
            build = self.builder(via, section.pop("class", None))
            for key in getattr(build, "path_settings", ()):
                if isinstance(section.get(key), str) and self.path is not None:
                    section[key] = (self.path.parent / section[key]).resolve()   # absolute stays absolute
            try:
                built.append(build(lines, **section))
            except TypeError as error:
                raise ValueError(f"[{via}]: {error}") from None
        return AdapterSet(built)

    def power(self):
        """PsuPower of [power] (not connected yet), or None; ValueError for a wrong section."""
        if self.power_settings is None:
            return None
        from asl_testing.bench.power import PsuPower
        from asl_testing.psu import PsuError
        try:
            return PsuPower.from_station(self.power_settings)
        except PsuError as error:
            raise ValueError(str(error)) from None

    def node_classes(self) -> dict[str, type]:
        """The classes of [nodes] by name (imported; ValueError if one is not found)."""
        return {name: load(f"[nodes] {name}", what) for name, what in self.nodes.items()}

    def dut_class(self) -> Optional[type]:
        """The class of [dut], or None."""
        return None if self.dut is None else load("[dut] class", self.dut)

    @staticmethod
    def builder(via: str, name: Optional[str]) -> Callable[..., Adapter]:
        """What builds the adapter of a via: class = "module:name" of its section, else the built-in one."""
        if name is not None:
            return load(f"[{via}] class", name)
        try:
            return VIAS[via]
        except KeyError:
            raise ValueError(f"via {via!r} has no adapter: give [{via}] class = \"module:name\" "
                             f"(built-in: {', '.join(VIAS)})") from None


def load(where: str, name: str):
    """The object of "module:name"; ValueError naming where it was written if it is not found."""
    module, _, attr = name.partition(":")
    if not module or not attr:
        raise ValueError(f"{where} = {name!r}: \"module:name\" expected")
    try:
        return getattr(importlib.import_module(module), attr)
    except (ImportError, AttributeError) as error:
        raise ValueError(f"{where} = {name!r} not found: {error}") from None
