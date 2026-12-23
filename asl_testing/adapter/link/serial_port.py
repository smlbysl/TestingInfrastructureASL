"""SerialAdapter: a COM port of the PC or of a USB serial adapter (Moxa), with pyserial (pip install pyserial).

    serial = SerialAdapter({MyChannels.SER2: {"port": "COM5", "baudrate": 115200}})

Line settings: port (required: "COM5", "/dev/ttyUSB0", or a pyserial URL such as "loop://"), baudrate (9600),
bytesize (8), parity ("N"), stopbits (1). One port per channel.

Give the channel a LengthSplitter (channel/framing.py): without it every read counts as one packet, although it may
hold half a message or two of them.
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.link.base import LinkAdapter


class SerialAdapter(LinkAdapter):
    line_keys = ("port", "baudrate", "bytesize", "parity", "stopbits")
    required = ("port",)

    def __init__(self, lines, **reading):
        super().__init__(lines, **reading)
        ports = [line["port"] for line in self.lines.values()]
        twice = {port for port in ports if ports.count(port) > 1}
        if twice:
            raise ValueError(f"serial port {', '.join(sorted(twice))} given to two channels; one port is one channel")

    def open_port(self, line: dict):
        try:
            import serial
        except ImportError:
            raise AdapterError("SerialAdapter needs pyserial: pip install pyserial") from None
        return serial.serial_for_url(line["port"], baudrate=line.get("baudrate", 9600),
                                     bytesize=line.get("bytesize", 8), parity=line.get("parity", "N"),
                                     stopbits=line.get("stopbits", 1), timeout=0)

    def read_port(self, port) -> list[bytes]:
        waiting = port.in_waiting
        return [port.read(waiting)] if waiting else []

    def write_port(self, port, line: dict, wire: bytes) -> None:
        port.write(wire)
