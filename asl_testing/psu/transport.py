"""How the commands of a power supply reach it: LAN (TCP socket), serial / USB virtual COM, or VISA.

    Transport          write(command), query(command) -> answer line, close()
    TcpTransport       host, port, timeout                 LAN socket (default of most supplies)
    SerialTransport    com, baudrate, xonxoff, timeout     RS-232 / RS-485 or USB virtual COM (pyserial), 8N1
    VisaTransport      resource, timeout                   any VISA resource (pyvisa)

Lines end with "\n" unless the model says otherwise (Psu.terminator_for, e.g. "\r" on a serial protocol).
A driver only sends text commands; which transport carries them is a setting of the station file
(transport = "tcp" | "serial" | "visa"). A new one is one registration: @transport("gpib") class ...
"""

__author__ = "İsmail Baysal"

import socket
import threading
from typing import Optional

from asl_testing.psu.errors import PsuError

TRANSPORTS: dict[str, type] = {}


def transport(name: str):
    def register(cls):
        TRANSPORTS[name] = cls
        cls.kind = name
        return cls
    return register


class Transport:
    """Text commands, one line each. Opened at the first command; one command at a time (a lock)."""
    kind = ""
    keys: tuple = ()                                    # settings it takes from the station file
    required: tuple = ()                                # of them, the ones it needs

    def __init__(self):
        self.lock = threading.Lock()

    def write(self, command: str) -> None:
        with self.lock:
            self._write(command)

    def query(self, command: str) -> str:
        with self.lock:
            self._write(command)
            return self._read_line()

    def close(self) -> None:
        pass

    def _write(self, command: str) -> None:
        raise NotImplementedError

    def _read_line(self) -> str:
        raise NotImplementedError


@transport("tcp")
class TcpTransport(Transport):
    keys = ("host", "port", "timeout")
    required = ("host",)

    def __init__(self, host: str, port: int, timeout: float = 2.0, terminator: str = "\n"):
        super().__init__()
        self.host, self.port, self.timeout, self.terminator = host, int(port), float(timeout), terminator
        self._sock: Optional[socket.socket] = None
        self._buffer = b""

    def __str__(self) -> str:
        return f"tcp {self.host}:{self.port}"

    def _connect(self) -> socket.socket:
        if self._sock is None:
            try:
                self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            except OSError as error:
                raise PsuError(f"cannot connect to {self.host}:{self.port}: {error}") from None
            self._buffer = b""
        return self._sock

    def _write(self, command: str) -> None:
        try:
            self._connect().sendall((command + self.terminator).encode("ascii"))
        except OSError as error:
            self._drop()
            raise PsuError(f"{self}: {command!r} not sent: {error}") from None

    def _read_line(self) -> str:
        eol = self.terminator[-1:].encode("ascii")        # an answer ends like a command ("\n" or "\r")
        sock = self._connect()
        try:
            while eol not in self._buffer:
                chunk = sock.recv(256)
                if not chunk:
                    raise OSError("connection closed")
                self._buffer += chunk
        except OSError as error:                         # socket.timeout too
            self._drop()
            raise PsuError(f"{self}: no answer: {error}") from None
        line, _, self._buffer = self._buffer.partition(eol)
        return line.decode("ascii", "replace").strip()

    def _drop(self) -> None:
        if self._sock is not None:
            self._sock.close()
        self._sock = None

    def close(self) -> None:
        with self.lock:
            self._drop()


@transport("serial")
class SerialTransport(Transport):
    keys = ("com", "baudrate", "xonxoff", "timeout")
    required = ("com",)

    def __init__(self, com: str, baudrate: int = 9600, timeout: float = 2.0, xonxoff: bool = False,
                 terminator: str = "\n"):
        super().__init__()
        self.com, self.baudrate, self.timeout, self.terminator = com, int(baudrate), float(timeout), terminator
        self.xonxoff = bool(xonxoff)                    # software handshake (8N1 always)
        self._conn = None

    def __str__(self) -> str:
        return f"serial {self.com}"

    def _connect(self):
        if self._conn is None:
            try:
                import serial
            except ImportError:
                raise PsuError("serial transport needs pyserial (pip install pyserial)") from None
            try:
                self._conn = serial.serial_for_url(self.com, baudrate=self.baudrate, timeout=self.timeout,
                                                   xonxoff=self.xonxoff)
            except Exception as error:
                raise PsuError(f"cannot open {self.com}: {error}") from None
        return self._conn

    def _write(self, command: str) -> None:
        self._connect().write((command + self.terminator).encode("ascii"))

    def _read_line(self) -> str:
        eol = self.terminator[-1:].encode("ascii")
        line = self._connect().read_until(eol)
        if not line.endswith(eol):
            raise PsuError(f"{self}: no answer")
        return line.decode("ascii", "replace").strip()

    def close(self) -> None:
        with self.lock:
            if self._conn is not None:
                self._conn.close()
            self._conn = None


@transport("visa")
class VisaTransport(Transport):
    keys = ("resource", "timeout")
    required = ("resource",)

    def __init__(self, resource: str, timeout: float = 2.0, terminator: str = "\n"):
        super().__init__()
        self.resource, self.timeout, self.terminator = resource, float(timeout), terminator
        self._inst = None

    def __str__(self) -> str:
        return f"visa {self.resource}"

    def _connect(self):
        if self._inst is None:
            try:
                import pyvisa
            except ImportError:
                raise PsuError("visa transport needs pyvisa (pip install pyvisa)") from None
            try:
                self._inst = pyvisa.ResourceManager().open_resource(self.resource)
                self._inst.timeout = int(self.timeout * 1000)
                self._inst.read_termination = self.terminator
                self._inst.write_termination = self.terminator
            except Exception as error:
                raise PsuError(f"cannot open {self.resource}: {error}") from None
        return self._inst

    def _write(self, command: str) -> None:
        self._connect().write(command)

    def _read_line(self) -> str:
        try:
            return self._connect().read().strip()
        except Exception as error:
            raise PsuError(f"{self}: no answer: {error}") from None

    def close(self) -> None:
        with self.lock:
            if self._inst is not None:
                self._inst.close()
            self._inst = None
