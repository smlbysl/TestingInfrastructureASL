"""via = "serial": a COM port of the PC or of a USB Moxa (pyserial).

    "rs485.p1" = { via = "serial", com = "COM6", baudrate = 9600 }
    "rs422.p2" = { via = "serial", serial = "TA1234", index = 2, baudrate = 115200 }    # Moxa by serial number
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Link
from asl_testing.station.via import via

SERIAL_KEYS = ("com", "serial", "index", "baudrate", "bytesize", "parity", "stopbits")


def serial_port(line: dict):
    """SerialPort of a serial line."""
    from asl_testing.adapter.link import SerialPort
    settings = {k: line[k] for k in ("serial", "index", "baudrate", "bytesize", "parity", "stopbits") if k in line}
    return SerialPort(port=line.get("com"), **settings)


def _check(channel, line) -> list[str]:
    if "com" not in line and "serial" not in line:
        return ["serial needs com (\"COM5\") or serial (serial number of the USB adapter) with index"]
    return []


def _status(channel, line) -> tuple:
    """The COM port exists (Moxa: by serial number)."""
    try:
        device = serial_port(line).device()
    except Exception as error:
        return False, str(error)
    try:
        from serial.tools import list_ports
        names = {p.device for p in list_ports.comports()}
    except ImportError:
        return False, "pyserial is not installed (pip install pyserial)"
    if device in names or "://" in device:
        return True, device
    return False, f"{device} not found (ports: {', '.join(sorted(names)) or 'none'})"


def _apply(channel, line, log) -> None:
    """Opens and closes the port."""
    port = serial_port(line)
    try:
        import serial
        conn = serial.serial_for_url(port.device(), **port.line_settings())
        conn.close()
        log(f"{channel.key}: {port.device()} opened and closed")
    except Exception as error:
        log(f"{channel.key}: cannot open the serial port: {error}")


@via("serial", keys=SERIAL_KEYS, links=(Link.RS232, Link.RS422, Link.RS485), check=_check,
     place=lambda ch, line: ("serial", line.get("com") or (line.get("serial"), line.get("index", 1))),
     status=_status, apply=_apply)
def build(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.link import SerialAdapter
    return SerialAdapter({ch: serial_port(line) for ch, line in lines.items()})
