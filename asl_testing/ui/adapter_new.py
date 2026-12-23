"""New adapter / DUT from asl-ui (Bench → İstasyon dosyası, Ekle menüsü), and what the page knows of an adapter class.

    create(project, name, kind, line_keys, required, settings, description)
        writes <header package>/adapters/<name>.py: a skeleton of a LinkAdapter (kind "link": a port per channel,
        open_port / read_port / write_port, like serial and UDP) or of an Adapter (kind "raw": send / receive)
        and returns its "module:Class". The page then puts [<via>] class = "module:Class" in the station and
        sets the via of the lines; the station is saved with its usual check.

    create_dut(project, cls, heartbeat, ready)
        writes <header package>/dut.py (or <snake of cls>.py if dut.py is there): a Dut subclass with its heartbeat
        (a message object "module:NAME" of the project, optional), the ready state and an @on reader to fill in;
        returns its "module:Class" for [dut] class.

    python -m asl_testing.ui.adapter_new --root R < {"classes": ["module:Class", ...]}
        in a separate process (the project code never runs inside the server): per class what the station editor
        shows: line_keys, required, the keyword settings of [<via>], path settings, and config_keys (an optional
        {protocol or "*": [keys]} of the class: the fields of config = {...} of a line).
"""

__author__ = "İsmail Baysal"

import argparse
import json
import keyword
import re
import sys
import traceback
from pathlib import Path

NAME = re.compile(r"[a-z][a-z0-9_]{0,40}")


class AdapterSkeletonError(ValueError):
    pass


def _camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_") if part) + "Adapter"


def _tuple(keys) -> str:
    keys = [str(k) for k in keys]
    return "(" + ", ".join(json.dumps(k) for k in keys) + ("," if len(keys) == 1 else "") + ")"


def render(name: str, kind: str, line_keys: list, required: list, settings: list, description: str = "") -> str:
    """The source of the skeleton (see the module text)."""
    cls = _camel(name)
    about = description.strip().replace('"""', "'") or "an adapter of this project"
    example = ", ".join(f"{k} = ..." for k in line_keys) or "..."
    params = ("*, " + "".join(f"{s}=None, " for s in settings)) if settings else ""
    keep = "".join(f"        self.{s} = {s}\n" for s in settings)
    head = f'''"""{cls}: {about}.

Station file:
    [interfaces]
    "<channel>" = {{ via = "{name}", {example} }}

    [{name}]
    class = "<this module>:{cls}"{"".join(f"{chr(10)}    {s} = ..." for s in settings)}

Line settings (one line per channel): {", ".join(line_keys) or "none"}; required: {", ".join(required) or "none"}.
"""

'''
    if kind == "link":
        return head + f'''from typing import Any

from asl_testing.adapter.link.base import LinkAdapter


class {cls}(LinkAdapter):
    """One port per channel: connect() opens the port of every line, the base reads it every poll_interval."""
    line_keys = {_tuple(line_keys)}
    required = {_tuple(required)}
    # config_keys = {{"*": ["bufferSize"]}}    # optional: the fields asl-ui offers for config = {{...}} of a line

    def __init__(self, lines, {params}**reading):
        super().__init__(lines, **reading)
{keep}
    def open_port(self, line: dict) -> Any:
        """Opens the port of one line and returns what read_port / write_port / close_port get."""
        raise NotImplementedError("{cls}.open_port: open the port of the line")

    def read_port(self, port) -> list[bytes]:
        """What is waiting in the port, without blocking: a list of packets, [] if nothing."""
        raise NotImplementedError("{cls}.read_port: read what is waiting")

    def write_port(self, port, line: dict, wire: bytes) -> None:
        """Writes the bytes of one packet."""
        raise NotImplementedError("{cls}.write_port: write the packet")

    def close_port(self, port) -> None:
        port.close()
'''
    return head + f'''import time
from typing import Optional

from asl_testing.adapter.base import Adapter, Polled, Received


class {cls}(Adapter):
    """send() writes one packet, receive() returns what arrived since the last call without waiting."""
    host_clock = True           # times are time.time(); False if the system gives its own clock
    line_keys = {_tuple(line_keys)}
    required = {_tuple(required)}
    # config_keys = {{"*": ["bufferSize"]}}    # optional: the fields asl-ui offers for config = {{...}} of a line

    def __init__(self, lines, {params}**reading):
        super().__init__(lines, **reading)
{keep}        for channel, line in self.lines.items():
            missing = [k for k in self.required if k not in line]
            if missing:
                raise ValueError(f"{{channel}}: {cls} line needs {{', '.join(missing)}}")

    def connect(self) -> None:
        """comm.open(): open the connection, write the settings of the lines."""

    def disconnect(self) -> None:
        """comm.close()."""

    def send(self, channel, wire: bytes) -> Optional[float]:
        line = self.line(channel)
        raise NotImplementedError(f"{cls}.send: write the bytes on the line of {{channel}} ({{line}})")

    def receive(self, channel) -> Polled:
        line = self.line(channel)
        packets: list[bytes] = []               # what arrived since the last call
        return Polled([Received(p, time.time()) for p in packets])
'''


def _package(project) -> tuple[str, Path]:
    specs = project.settings.get("projects") or []
    if not specs:
        raise AdapterSkeletonError("[tool.asl] projects is not set: the adapter goes beside the header")
    module = str(specs[0]).partition(":")[0]
    package = module.rpartition(".")[0]
    folder = project.root.joinpath(*package.split(".")) if package else project.root
    return package, folder


def create(project, name: str, kind: str = "link", line_keys=(), required=(), settings=(), description: str = "") -> dict:
    """Writes the skeleton beside the header (adapters/<name>.py); refuses a file that is there."""
    name = str(name).strip()
    if not NAME.fullmatch(name) or keyword.iskeyword(name):
        raise AdapterSkeletonError("name: lower case letters, digits and _ (it is the via name too)")
    if kind not in ("link", "raw"):
        raise AdapterSkeletonError('kind: "link" or "raw"')
    clean = lambda xs: [x for x in dict.fromkeys(str(x).strip() for x in xs or []) if x]   # noqa: E731
    line_keys, required, settings = clean(line_keys), clean(required), clean(settings)
    for k in [*line_keys, *settings]:
        if not k.isidentifier() or keyword.iskeyword(k):
            raise AdapterSkeletonError(f"{k!r}: a setting name is a Python name")
    if set(required) - set(line_keys):
        raise AdapterSkeletonError("required: only line settings can be required")
    if set(settings) & {"lines", "manual", "poll_interval", "log", "reading"}:
        raise AdapterSkeletonError("settings: lines, manual, poll_interval and log are the base's")
    package, folder = _package(project)
    target = folder / "adapters"
    path = target / f"{name}.py"
    if path.exists():
        raise AdapterSkeletonError(f"{path.relative_to(project.root)} is there already")
    target.mkdir(parents=True, exist_ok=True)
    init = target / "__init__.py"
    if (folder / "__init__.py").is_file() and not init.exists():
        init.write_text('"""Adapters of the project (asl-ui writes new ones here)."""\n', encoding="utf-8")
    path.write_text(render(name, kind, line_keys, required, settings, description), encoding="utf-8")
    module = ".".join([*(package.split(".") if package else []), "adapters", name])
    return {"file": path.relative_to(project.root).as_posix(), "module": module, "class": _camel(name),
            "spec": f"{module}:{_camel(name)}", "via": name}


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def render_dut(cls: str, heartbeat: str = "", ready: str = "OPERATIONAL") -> str:
    module, _, obj = heartbeat.partition(":")
    head = f'from {module} import {obj}\n' if obj else ""
    beat = obj or "None"
    reader = (f"""
    @on({obj})
    def read_status(self, values):
        \"\"\"Sets the state from the fields of the heartbeat (values: the received message).\"\"\"
        self.state = {json.dumps(ready)}         # e.g. STATES.get(values.mode, "UNKNOWN")
""" if obj else """
    # @on(STATUS)
    # def read_status(self, values):
    #     self.state = STATES.get(values.mode, "UNKNOWN")
""")
    return f'''"""{cls}: the device under test of this project, given in [dut] class of a station (bench.dut).

The heartbeat message sets the state; without it for lost_after seconds the state is LOST. bench.dut.ensure(ready)
waits until the device is ready (boot_timeout); a request go_<STATE>() is written as a method.
"""

from asl_testing import Dut, on
{head}

class {cls}(Dut):
    heartbeat = {beat}
    lost_after = 1.0                    # seconds without the heartbeat: LOST
    boot_timeout = 10.0                 # seconds from power on to {ready}
    ready = {json.dumps(ready)}
    # transitions = {{"OFF": {{"BOOTING"}}, "BOOTING": {{{json.dumps(ready)}, "LOST"}}}}    # optional: checked as rules
{reader}'''


def create_dut(project, cls: str, heartbeat: str = "", ready: str = "OPERATIONAL") -> dict:
    """Writes the DUT skeleton beside the header; refuses a class name that is not a Python name."""
    cls, heartbeat, ready = str(cls).strip(), str(heartbeat or "").strip(), (str(ready or "").strip() or "OPERATIONAL")
    if not cls.isidentifier() or keyword.iskeyword(cls) or not cls[0].isupper():
        raise AdapterSkeletonError("class: a Python class name starting with a capital (MyDut)")
    if heartbeat and not re.fullmatch(r"[A-Za-z_][\w.]*:[A-Za-z_]\w*", heartbeat):
        raise AdapterSkeletonError('heartbeat: "module:NAME" of a message object, or empty')
    if not re.fullmatch(r"[A-Za-z_][\w]*", ready):
        raise AdapterSkeletonError("ready: a state name (OPERATIONAL)")
    package, folder = _package(project)
    path = folder / "dut.py"
    if path.exists():
        path = folder / f"{_snake(cls)}.py"
    if path.exists():
        raise AdapterSkeletonError(f"{path.relative_to(project.root)} is there already")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(render_dut(cls, heartbeat, ready), encoding="utf-8")
    module = ".".join([*(package.split(".") if package else []), path.stem])
    return {"file": path.relative_to(project.root).as_posix(), "module": module, "class": cls, "spec": f"{module}:{cls}"}


def render_node(cls: str, scenario: str = "normal") -> str:
    return f'''"""{cls}: a simulated unit of this project, given in [nodes] of a station (bench.node("<name>")).

messages() gives the node's own message objects (direction TX); @on(MESSAGE) answers a received message;
self.every(period, fn) sends periodically from on_open. What a test sets on the node (scenario) goes back at its end.
"""

from asl_testing import Node, on
# from <project>.messages import <message class>


class {cls}(Node):
    scenario = {json.dumps(scenario)}             # a test may change it; the next test starts with {json.dumps(scenario)} again

    def messages(self):
        return {{}}                          # e.g. {{"answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}}

    def on_open(self):
        pass                                # e.g. self.every(0.05, self.send_status)

    def on_reset(self):
        pass                                # what does not reach the next test

    # @on(REQUEST)
    # def answer(self, values):
    #     if self.scenario != "no_answer":
    #         self.play(self.msg["answer"])
'''


def create_node(project, cls: str, scenario: str = "normal") -> dict:
    """Writes an empty Node skeleton beside the header (nodes/<snake>.py, or <snake>.py); refuses a file that is there."""
    cls, scenario = str(cls).strip(), (str(scenario or "").strip() or "normal")
    if not cls.isidentifier() or keyword.iskeyword(cls) or not cls[0].isupper():
        raise AdapterSkeletonError("class: a Python class name starting with a capital (MotorNode)")
    if not re.fullmatch(r"[A-Za-z_]\w*", scenario):
        raise AdapterSkeletonError("scenario: a name (normal)")
    package, folder = _package(project)
    path = folder / f"{_snake(cls)}.py"
    if path.exists():
        raise AdapterSkeletonError(f"{path.relative_to(project.root)} is there already")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(render_node(cls, scenario), encoding="utf-8")
    module = ".".join([*(package.split(".") if package else []), path.stem])
    return {"file": path.relative_to(project.root).as_posix(), "module": module, "class": cls, "spec": f"{module}:{cls}"}


# ------------------------------------------------------------------------ what the editor shows of a class

def describe(spec: str) -> dict:
    from asl_testing.bench.station import load
    from asl_testing.ui.station_edit import _keywords
    cls = load("class", spec)
    config = getattr(cls, "config_keys", None)
    if isinstance(config, (list, tuple)):
        config = {"*": list(config)}
    return {"class": spec,
            "line_keys": list(getattr(cls, "line_keys", ()) or ()),
            "required": list(getattr(cls, "required", ()) or ()),
            "section": _keywords(cls),
            "paths": list(getattr(cls, "path_settings", ()) or ()),
            "config_keys": {str(k): [str(x) for x in v] for k, v in (config or {}).items()}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args(argv)
    sys.path[:0] = [str(Path(args.root).resolve())]
    request = json.load(sys.stdin)
    out = {}
    for spec in request.get("classes") or []:
        try:
            out[spec] = describe(str(spec))
        except Exception as e:                              # noqa: BLE001 - the page shows it
            last = traceback.extract_tb(e.__traceback__)[-1:]
            where = f" ({Path(last[0].filename).name}:{last[0].lineno})" if last else ""
            out[spec] = {"error": f"{type(e).__name__}: {e}{where}"}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
