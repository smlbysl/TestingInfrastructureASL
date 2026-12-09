"""What a line of a station file goes through (via = ...): its settings, their check, and the adapter it builds.

    serial    a COM port of the PC or of a USB Moxa (pyserial)      com | serial + index, baudrate, bytesize,
                                                                    parity, stopbits
    udp       Ethernet straight from the PC                         ip, port (the device), local_port, local_ip
    httpcom   the HttpCom service                                   settings of the line in HttpCom (its INI:
                                                                    com, baudrate, ip, port ...), config = {...}
                                                                    (HttpCom config of the interface), interface
    sim       simulated HttpCom (FakeHttpComAdapter)                interface

A new kind is one registration: @via("can", keys=..., links=...) def build(name, lines, station, bench).
"""

__author__ = "İsmail Baysal"

from dataclasses import dataclass, fields
from typing import Callable, Iterable, Optional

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


VIAS: dict[str, Via] = {}


def via(name: str, keys: Optional[Iterable[str]] = (), links: Optional[Iterable[Link]] = None, check=None,
        place=None):
    """Registers a kind of line: build({channel: line settings}, station, bench) -> Adapter."""
    def register(build):
        VIAS[name] = Via(name, build, None if keys is None else frozenset(keys),
                         None if links is None else frozenset(Link(x) for x in links), check, place)
        return build
    return register


# ---------------------------------------------------------------- serial (COM port, USB Moxa)

SERIAL_KEYS = ("com", "serial", "index", "baudrate", "bytesize", "parity", "stopbits")


def serial_port(line: dict):
    """SerialPort of a serial line."""
    from asl_testing.adapter.link import SerialPort
    settings = {k: line[k] for k in ("serial", "index", "baudrate", "bytesize", "parity", "stopbits") if k in line}
    return SerialPort(port=line.get("com"), **settings)


def _check_serial(channel, line) -> list[str]:
    if "com" not in line and "serial" not in line:
        return ["serial needs com (\"COM5\") or serial (serial number of the USB adapter) with index"]
    return []


@via("serial", keys=SERIAL_KEYS, links=(Link.RS232, Link.RS422, Link.RS485), check=_check_serial,
     place=lambda ch, line: ("serial", line.get("com") or (line.get("serial"), line.get("index", 1))))
def _serial(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.link import SerialAdapter
    return SerialAdapter({ch: serial_port(line) for ch, line in lines.items()})


# ---------------------------------------------------------------- udp

def udp_settings(line: dict):
    from asl_testing.adapter.link import Udp
    return Udp((line.get("local_ip", "0.0.0.0"), int(line["local_port"])), (line["ip"], int(line["port"])))


def _check_udp(channel, line) -> list[str]:
    missing = [k for k in ("ip", "port", "local_port") if k not in line]
    return [f"udp needs {', '.join(missing)} (local_port = 0: any free port)"] if missing else []


@via("udp", keys=("ip", "port", "local_port", "local_ip"), links=(Link.ETHERNET,), check=_check_udp,
     place=lambda ch, line: ("udp", line.get("local_ip", "0.0.0.0"), line.get("local_port") or f"any {ch.key}"))
def _udp(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.link import UdpAdapter
    return UdpAdapter({ch: udp_settings(line) for ch, line in lines.items()})


# ---------------------------------------------------------------- httpcom and its simulation

def httpcom_number(channel: Channel, line: dict) -> Optional[int]:
    """HttpCom interface number of a line: interface = N, or the digits of the channel's port name."""
    return line.get("interface", channel.interface)


def httpcom_protocol(channel: Channel) -> str:
    from asl_testing.adapter.httpcom.adapter import LINK_PROTOCOLS
    return LINK_PROTOCOLS[channel.link]


def config_type(channel: Channel):
    """HttpCom config class of the channel's link (EthernetConfig, Rs422Config, Mil1553Config)."""
    from asl_testing.adapter.httpcom.protocols import EthernetProtocol, Mil1553Protocol, Rs422Protocol
    protocols = {"ethernet": EthernetProtocol, "rs422": Rs422Protocol, "mil1553": Mil1553Protocol}
    return protocols[httpcom_protocol(channel)].config_type


def httpcom_config(channel: Channel, line: dict):
    """The config object of a line's config = {...} table, or None."""
    table = line.get("config")
    return None if table is None else config_type(channel)(**table)


def _check_httpcom(channel, line) -> list[str]:
    problems = []
    if httpcom_number(channel, line) is None:
        problems.append("no HttpCom interface number: a port name with digits (\"rs422.p1\") or interface = N")
    table = line.get("config")
    if table is not None:
        if not isinstance(table, dict):
            problems.append("config must be a table of HttpCom config keys")
        else:
            known = {f.name for f in fields(config_type(channel))}
            unknown = set(table) - known
            if unknown:
                problems.append(f"config: {config_type(channel).__name__} has no {', '.join(sorted(unknown))} "
                                f"(keys: {', '.join(sorted(known))})")
    for key, value in line.items():
        if key not in ("config",) and isinstance(value, (dict, list)):
            problems.append(f"{key}: a single value expected (HttpCom settings of the line)")
    return problems


@via("httpcom", keys=None, check=_check_httpcom,
     place=lambda ch, line: ("httpcom", httpcom_protocol(ch), httpcom_number(ch, line)))
def _httpcom(lines: dict, station, bench) -> Adapter:
    from asl_testing.station.errors import StationError
    if bench is None:
        raise StationError("via httpcom: the bench makes the HttpCom adapter (Bench.create_httpcom)")
    return bench.create_httpcom(list(lines), station)


@via("sim", keys=("interface",),
     place=lambda ch, line: ("sim", httpcom_protocol(ch), httpcom_number(ch, line)))
def _sim(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.httpcom.fake import FakeHttpComAdapter
    return FakeHttpComAdapter(channels=list(lines),
                              interfaces={ch: httpcom_number(ch, line) for ch, line in lines.items()})
