"""SerialAdapter: serial channels over a USB Moxa (each of its ports is a COM port) or a serial port of the PC.

    SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200),             # Moxa 1, port 1
                   MyChannels.SER2:    SerialPort("COM6", baudrate=460800, parity="E"), # Moxa 1, port 2
                   MyChannels.SER3:    SerialPort.find(serial="TA1234", index=1)})      # Moxa 2, port 1

One port is one channel. RS-422 or RS-232 is a setting of the Moxa port (its driver), not of the adapter.
A serial line is a byte stream: give the channel a stream splitter (Framing(stream=LengthSplitter(...))),
otherwise every read is handed on as one packet.

SerialPort.find picks a port by the serial number of the Moxa and the place of the port on it, because Windows
may give the Moxa other COM numbers when it is put into another USB socket; it is looked up on every open.
Needs pyserial (pip install pyserial); a bench without serial channels does not.
"""

__author__ = "İsmail Baysal"

from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Optional

from asl_testing.adapter.base import AdapterError, _channel_of
from asl_testing.adapter.link.base import LinkAdapter


@dataclass(frozen=True)
class SerialPort:
    port: Optional[str] = None          # "COM5", "/dev/ttyUSB0", "loop://"
    baudrate: int = 115200
    bytesize: int = 8
    parity: str = "N"                   # "N", "E", "O", "M", "S"
    stopbits: float = 1
    serial: Optional[str] = None        # find(): serial number of the USB adapter
    index: int = 1                      # find(): place of the port on it (1: first)

    @classmethod
    def find(cls, serial: str, index: int = 1, **settings) -> "SerialPort":
        """The index-th port (1, 2, ...) of the USB serial adapter with the serial number, looked up on open."""
        return cls(serial=serial, index=index, **settings)

    def device(self) -> str:
        """Name of the port to open (find(): looked up now)."""
        if self.port is not None:
            return self.port
        ports = sorted((p for p in _list_ports() if (p.serial_number or "").startswith(self.serial)),
                       key=lambda p: (p.location or "", p.device))
        if not 1 <= self.index <= len(ports):
            raise AdapterError(f"no port {self.index} of serial number {self.serial} "
                               f"(found {len(ports)}: {', '.join(p.device for p in ports) or 'none'})")
        return ports[self.index - 1].device

    @property
    def key(self):
        return self.port if self.port is not None else (self.serial, self.index)

    def line_settings(self) -> dict[str, Any]:
        return {"baudrate": self.baudrate, "bytesize": self.bytesize, "parity": self.parity,
                "stopbits": self.stopbits}


class SerialAdapter(LinkAdapter):
    def port_key(self, settings: SerialPort):
        return settings.key

    def connect(self, settings: SerialPort):
        serial = _pyserial()
        return serial.serial_for_url(settings.device(), timeout=self.read_timeout, write_timeout=1.0,
                                     **settings.line_settings())

    def read(self, conn) -> list[tuple[bytes, Any]]:
        data = conn.read(max(1, conn.in_waiting))       # waits at most read_timeout for the first byte
        if not data:
            return []
        if conn.in_waiting:
            data += conn.read(conn.in_waiting)
        return [(data, None)]

    def write(self, conn, settings, wire: bytes) -> None:
        conn.write(wire)

    def disconnect(self, conn) -> None:
        conn.close()

    def drain(self, conn) -> None:
        conn.reset_input_buffer()

    # ---------------------------------------------------------------- config: the line settings

    def get_config(self, target) -> dict[str, Any]:
        """Line settings of the target's port (baudrate, bytesize, parity, stopbits)."""
        return self._settings(_channel_of(target)).line_settings()

    def set_config(self, target, config: Optional[SerialPort] = None, **settings) -> None:
        """Changes line settings of the port (open: at once); config: a SerialPort with the new settings."""
        channel = _channel_of(target)
        current = self._settings(channel)
        names = {f.name for f in fields(SerialPort)} - {"port", "serial", "index"}
        unknown = set(settings) - names
        if unknown:
            raise AdapterError(f"{channel}: unknown serial settings {sorted(unknown)}")
        if config is not None:
            settings = {**{k: v for k, v in asdict(config).items() if k in names}, **settings}
        new = replace(current, **settings)
        conn = self._conns.get(self.port_key(current))
        if conn is not None:
            conn.apply_settings({**conn.get_settings(), **new.line_settings()})
        self.ports[channel] = new
        self.log.info("%s: serial settings %s", channel, new.line_settings())


def _pyserial():
    try:
        import serial
    except ImportError:
        raise AdapterError("SerialAdapter needs pyserial: pip install pyserial") from None
    return serial


def _list_ports():
    _pyserial()
    from serial.tools import list_ports
    return list_ports.comports()
