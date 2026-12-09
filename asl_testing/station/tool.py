"""asl-station: brings a station to what its file says, outside the test run.

    asl-station status lab2     everything of the station, OK or not
    asl-station check  lab2     only what differs; changes nothing (exit code 1 if something differs)
    asl-station apply  lab2     makes it so, then checks again; does nothing that is already right

    python -m asl_testing.station apply lab2            # the same without the console script
    from asl_testing.station import check, apply        # the same from Python: check("lab2") -> [Item]

What is looked at:
    httpcom service     runs (answers at [httpcom] url)                   apply: start, wait until it answers
    httpcom INI         sections of the httpcom lines as wanted            apply: write, restart the service
    httpcom config      config = {...} of the lines (needs client = ...)   apply: post the config
    serial lines        the COM port exists (Moxa: by serial number)       apply: open and close it
    udp lines           the local port is free                             apply: open and close it
    power               the supply answers, [power.output.N] values set    apply: set them (outputs not switched)

A test run does only the quick part (ready(): service runs, INI in sync) and stops with "run asl-station apply"
when the station is not ready; the adapter writes the configs when it opens.
"""

__author__ = "İsmail Baysal"

import argparse
import socket
import sys
from dataclasses import dataclass
from typing import Optional, Union

from asl_testing.station.errors import StationError
from asl_testing.station.file import Station
from asl_testing.station.httpcom import HttpComSide
from asl_testing.station.via import httpcom_config, serial_port, udp_settings


@dataclass
class Item:
    what: str                   # "httpcom service", "rs485.p1 serial", ...
    ok: bool
    detail: str = ""

    def __str__(self) -> str:
        return f"{'OK  ' if self.ok else 'DIFF'}  {self.what}" + (f": {self.detail}" if self.detail else "")


def _station(station: Union[str, Station]) -> Station:
    return station if isinstance(station, Station) else Station.load(station)


def _channels(st: Station):
    channels = st.channels()
    st.check(channels)
    return channels


# ---------------------------------------------------------------- check

def status(station: Union[str, Station]) -> list[Item]:
    """Every part of the station with OK / DIFF. Changes nothing."""
    st = _station(station)
    channels = _channels(st)
    items = []
    side = HttpComSide(st, channels)
    if side.used:
        running = side.service.running()
        items.append(Item("httpcom service", running, side.service.url or "no url"))
        if side.ini_path is None:
            items.append(Item("httpcom INI", True, "not managed (no [httpcom] ini)"))
        else:
            diffs = side.ini_differences()
            items.append(Item("httpcom INI", not diffs, "; ".join(diffs) or str(side.ini_path)))
        items += _config_items(st, side, running)
    for ch, line in st.lines_via("serial", channels).items():
        items.append(_serial_item(ch, line))
    for ch, line in st.lines_via("udp", channels).items():
        items.append(_udp_item(ch, line))
    if st.power:
        items += _power_items(st.power)
    return items


def check(station: Union[str, Station]) -> list[Item]:
    """What differs from the station file ([] if the station is ready). Changes nothing."""
    return [item for item in status(station) if not item.ok]


def ready(station: Union[str, Station]) -> list[str]:
    """Quick check of a test run: the HttpCom service runs and its INI is in sync ([] if ready)."""
    st = _station(station)
    side = HttpComSide(st, st.channels())
    if not side.used:
        return []
    if not side.service.running():
        return [f"HttpCom service does not answer at {side.service.url}"]
    return side.ini_differences()


def _config_items(st: Station, side: HttpComSide, running: bool) -> list[Item]:
    wanted = {ch: httpcom_config(ch, st.settings(ch)) for ch in side.channels}
    wanted = {ch: config for ch, config in wanted.items() if config is not None}
    if not wanted:
        return []
    adapter = side.adapter() if running else None
    items = []
    for ch, config in wanted.items():
        name = f"{ch.key} config"
        if adapter is None:
            items.append(Item(name, True, "not checked (" + ("service not running" if not running else
                                                              "no [httpcom] client") + "); written when the adapter opens"))
            continue
        have = adapter.get_config(ch)
        diffs = [f"{k} = {have.get(k)!r}, wanted {v!r}" for k, v in config.to_body().items()
                 if k in st.settings(ch)["config"] and have.get(k) != v]
        items.append(Item(name, not diffs, "; ".join(diffs)))
    return items


def _serial_item(ch, line) -> Item:
    try:
        device = serial_port(line).device()
    except Exception as error:
        return Item(f"{ch.key} serial", False, str(error))
    try:
        from serial.tools import list_ports
        names = {p.device for p in list_ports.comports()}
    except ImportError:
        return Item(f"{ch.key} serial", False, "pyserial is not installed (pip install pyserial)")
    if device in names or "://" in device:
        return Item(f"{ch.key} serial", True, device)
    return Item(f"{ch.key} serial", False, f"{device} not found (ports: {', '.join(sorted(names)) or 'none'})")


def _udp_item(ch, line) -> Item:
    local = udp_settings(line).local
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(local)
    except OSError as error:
        return Item(f"{ch.key} udp", False, f"local {local[0]}:{local[1]} not free: {error}")
    return Item(f"{ch.key} udp", True, f"local {local[0]}:{local[1]}")


def _power_items(settings: dict) -> list[Item]:
    """The supply answers; the values of [power.output.N] are set on it (outputs are not switched)."""
    from asl_testing.psu import PsuError, defaults, make_psu
    try:
        psu = make_psu(settings)
    except PsuError as error:
        return [Item("power", False, str(error))]
    try:
        items = [Item("power", True, f"{psu.identify()} ({psu.transport or 'simulated'})")]
        if psu.transport is None:                       # simulated: nothing kept between runs
            return items
        for out, values in defaults(settings).items():
            have = psu.settings(out)
            diffs = [f"{k} {getattr(have, k)}, wanted {v}" for k, v in values.items()
                     if k in ("voltage", "current") and abs(getattr(have, k) - v) > psu.tolerance]
            items.append(Item(f"power output {out}", not diffs, "; ".join(diffs)))
        return items
    except PsuError as error:
        return [Item("power", False, str(error))]
    finally:
        psu.close()


# ---------------------------------------------------------------- apply

def _apply_power(settings: dict, log) -> None:
    from asl_testing.psu import PsuError, defaults, make_psu
    from asl_testing.power import PsuPower
    try:
        psu = make_psu(settings)
    except PsuError as error:
        log(f"power: {error}")
        return
    try:
        for item in _power_items(settings):
            if item.what.startswith("power output") and not item.ok:
                out = int(item.what.split()[-1])
                log(f"power output {out}: {item.detail}")
                PsuPower(psu, defaults={out: defaults(settings)[out]})      # writes the values, switches nothing
    except PsuError as error:
        log(f"power: {error}")
    finally:
        psu.close()


def apply(station: Union[str, Station], log=print) -> list[Item]:
    """Brings the station to its file, then checks again; returns what still differs ([] if ready)."""
    st = _station(station)
    channels = _channels(st)
    side = HttpComSide(st, channels)
    if side.used:
        timeout = float(side.settings.get("ready_timeout", 30))
        if not side.service.running():
            log("starting the HttpCom service")
            side.service.start()
            if not side.service.wait_ready(timeout):
                raise StationError(f"HttpCom service does not answer at {side.service.url} after {timeout} s")
        if side.ini_path is not None and side.ini_differences():
            log(f"writing {side.ini_path}")
            side.write_ini()
            log("restarting the HttpCom service")
            side.service.restart()
            if not side.service.wait_ready(timeout):
                raise StationError(f"HttpCom service does not answer at {side.service.url} after the restart")
        adapter = side.adapter()
        if adapter is not None:
            for item in _config_items(st, side, True):
                if not item.ok:
                    ch = next(c for c in side.channels if item.what == f"{c.key} config")
                    log(f"{ch.key}: config {item.detail}")
                    adapter.set_config(ch, **st.settings(ch)["config"])   # only the keys of the file
    for ch, line in st.lines_via("serial", channels).items():
        _try_serial(ch, line, log)
    for ch, line in st.lines_via("udp", channels).items():
        _try_udp(ch, line, log)
    if st.power:
        _apply_power(st.power, log)
    return check(st)


def _try_serial(ch, line, log) -> None:
    port = serial_port(line)
    try:
        import serial
        conn = serial.serial_for_url(port.device(), **port.line_settings())
        conn.close()
        log(f"{ch.key}: {port.device()} opened and closed")
    except Exception as error:
        log(f"{ch.key}: cannot open the serial port: {error}")


def _try_udp(ch, line, log) -> None:
    local = udp_settings(line).local
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(local)
        log(f"{ch.key}: local {local[0]}:{local[1]} opened and closed")
    except OSError as error:
        log(f"{ch.key}: cannot open local {local[0]}:{local[1]}: {error}")


# ---------------------------------------------------------------- command line

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="asl-station", description="Checks and sets up a test station.")
    parser.add_argument("command", choices=("status", "check", "apply"))
    parser.add_argument("station", help="name (stations/<name>.toml) or path of the station file")
    parser.add_argument("--stations-dir", help="folder of the station files (default: <project root>/stations)")
    args = parser.parse_args(argv)
    if args.stations_dir:
        import os
        os.environ["ASL_STATIONS"] = args.stations_dir
    try:
        if args.command == "status":
            items = status(args.station)
            for item in items:
                print(item)
            return 0 if all(i.ok for i in items) else 1
        if args.command == "check":
            items = check(args.station)
            for item in items:
                print(item)
            print("station ready" if not items else f"{len(items)} difference(s): asl-station apply {args.station}")
            return 0 if not items else 1
        items = apply(args.station)
        for item in items:
            print(item)
        print("station ready" if not items else f"{len(items)} difference(s) left")
        return 0 if not items else 1
    except StationError as error:
        print(error, file=sys.stderr)
        return 2
