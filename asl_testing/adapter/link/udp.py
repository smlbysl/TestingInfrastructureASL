"""UdpAdapter: Ethernet channels over UDP, straight from the network card of the PC.

    UdpAdapter({MyChannels.DIAG:  Udp(local=("0.0.0.0", 5001), remote=("192.168.1.50", 5000)),
                MyChannels.DIAG2: Udp(local=("0.0.0.0", 5002), remote=("192.168.1.51", 5000))})

Each channel has its own local port by default: a datagram on that port belongs to the channel. Channels may
share a local port; then a datagram belongs to the channel whose remote address sent it (no channel: logged and
dropped). A datagram is a whole packet (Framing.stream, if given, still cuts it).
"""

__author__ = "İsmail Baysal"

import select
import socket
from dataclasses import dataclass
from typing import Optional

from asl_testing.adapter.link.base import LinkAdapter
from asl_testing.channel.channel import Channel


@dataclass(frozen=True)
class Udp:
    local: tuple[str, int]              # address and port the PC receives on ("0.0.0.0": every card)
    remote: tuple[str, int]             # address and port of the device (sends go there)


class UdpAdapter(LinkAdapter):
    def port_key(self, settings: Udp):
        return settings.local

    def check_shared(self, key, channels: list[Channel]) -> None:
        remotes = [self.ports[ch].remote for ch in channels]
        if len(set(remotes)) != len(remotes):
            raise ValueError(f"{', '.join(map(str, channels))} share local port {key} and a remote address: "
                             f"a datagram could not be told apart")

    def connect(self, settings: Udp):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(settings.local)
        except OSError:
            sock.close()
            raise
        return sock

    def read(self, sock) -> list[tuple[bytes, tuple]]:
        ready, _, _ = select.select([sock], [], [], self.read_timeout)
        items = []
        while ready:
            data, source = sock.recvfrom(65535)
            items.append((data, source))
            ready, _, _ = select.select([sock], [], [], 0)
        return items

    def write(self, sock, settings: Udp, wire: bytes) -> None:
        sock.sendto(wire, settings.remote)

    def disconnect(self, sock) -> None:
        sock.close()

    def drain(self, sock) -> None:
        sock.setblocking(False)
        try:
            while True:
                sock.recvfrom(65535)
        except (BlockingIOError, OSError):
            pass
        finally:
            sock.setblocking(True)

    def route(self, channels: list[Channel], source) -> Optional[Channel]:
        if len(channels) == 1:
            return channels[0]
        for channel in channels:
            remote = self.ports[channel].remote
            if source[0] == _ip(remote[0]) and source[1] == remote[1]:
                return channel
        return None

    def bound(self, channel) -> tuple[str, int]:
        """Local address the channel's socket is bound to (port 0 in the settings: the one the system chose)."""
        return self._conns[self.port_key(self.ports[channel])].getsockname()


def _ip(host: str) -> str:
    try:
        return socket.gethostbyname(host)
    except OSError:
        return host
