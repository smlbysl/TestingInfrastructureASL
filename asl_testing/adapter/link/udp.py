"""UdpAdapter: Ethernet straight from the PC, one UDP socket per channel.

    udp = UdpAdapter({MyChannels.DIAG: {"ip": "192.168.1.50", "port": 5000, "local_port": 5001}})

Line settings: ip and port of the device (required: where packets are sent), local_port (required: where packets
are received), local_ip ("0.0.0.0": every interface of the PC). One datagram is one packet. Datagrams from any
sender on local_port belong to the channel.
"""

__author__ = "İsmail Baysal"

import socket

from asl_testing.adapter.link.base import LinkAdapter


class UdpAdapter(LinkAdapter):
    line_keys = ("ip", "port", "local_port", "local_ip")
    required = ("ip", "port", "local_port")
    max_size = 65535

    def __init__(self, lines, **reading):
        super().__init__(lines, **reading)
        local = [(line.get("local_ip", "0.0.0.0"), line["local_port"]) for line in self.lines.values()]
        twice = {f"{ip}:{port}" for ip, port in local if local.count((ip, port)) > 1}
        if twice:
            raise ValueError(f"local port {', '.join(sorted(twice))} given to two channels; one port is one channel")

    def open_port(self, line: dict) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind((line.get("local_ip", "0.0.0.0"), line["local_port"]))
            sock.setblocking(False)
        except Exception:
            sock.close()
            raise
        return sock

    def read_port(self, sock: socket.socket) -> list[bytes]:
        packets = []
        while True:
            try:
                data, _ = sock.recvfrom(self.max_size)
            except (BlockingIOError, InterruptedError):
                return packets
            packets.append(data)

    def write_port(self, sock: socket.socket, line: dict, wire: bytes) -> None:
        sock.sendto(wire, (line["ip"], line["port"]))
