"""via = "udp": Ethernet straight from the PC.

    "ethernet.p2" = { via = "udp", ip = "192.168.1.51", port = 5000, local_port = 5002 }
"""

__author__ = "İsmail Baysal"

import socket

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Link
from asl_testing.station.via import via


def udp_settings(line: dict):
    from asl_testing.adapter.link import Udp
    return Udp((line.get("local_ip", "0.0.0.0"), int(line["local_port"])), (line["ip"], int(line["port"])))


def _check(channel, line) -> list[str]:
    missing = [k for k in ("ip", "port", "local_port") if k not in line]
    return [f"udp needs {', '.join(missing)} (local_port = 0: any free port)"] if missing else []


def _bind(line) -> tuple:
    local = udp_settings(line).local
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(local)
    except OSError as error:
        return False, f"local {local[0]}:{local[1]} not free: {error}"
    return True, f"local {local[0]}:{local[1]}"


def _status(channel, line) -> tuple:
    """The local port is free."""
    return _bind(line)


def _apply(channel, line, log) -> None:
    """Opens and closes the local port."""
    ok, detail = _bind(line)
    log(f"{channel.key}: {detail} opened and closed" if ok else f"{channel.key}: cannot open {detail}")


@via("udp", keys=("ip", "port", "local_port", "local_ip"), links=(Link.ETHERNET,), check=_check,
     place=lambda ch, line: ("udp", line.get("local_ip", "0.0.0.0"), line.get("local_port") or f"any {ch.key}"),
     status=_status, apply=_apply)
def build(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.link import UdpAdapter
    return UdpAdapter({ch: udp_settings(line) for ch, line in lines.items()})
