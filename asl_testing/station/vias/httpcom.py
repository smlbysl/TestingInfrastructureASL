"""via = "httpcom": the HttpCom service. The settings of the line go to its INI (asl station apply),
config = {...} to the HttpCom config of the interface (when the adapter opens). The service, INI and config
are checked by asl station itself (station/httpcom.py HttpComSide).

    "rs422.p1"    = { via = "httpcom", com = "COM3", baudrate = 115200, config = { buffersize = 500 } }
    "ethernet.p1" = { via = "httpcom", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"""

__author__ = "İsmail Baysal"

from dataclasses import fields
from typing import Optional

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel
from asl_testing.station.via import via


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


def _check(channel, line) -> list[str]:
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


@via("httpcom", keys=None, check=_check,
     place=lambda ch, line: ("httpcom", httpcom_protocol(ch), httpcom_number(ch, line)))
def build(lines: dict, station, bench) -> Adapter:
    from asl_testing.station.errors import StationError
    if bench is None:
        raise StationError("via httpcom: the bench makes the HttpCom adapter (Bench.create_httpcom)")
    return bench.create_httpcom(list(lines), station)
