"""New project, save as, link: the project wizard of asl-ui (Dosya → Yeni proje / Aç / Farklı kaydet).

A new project has this layout (no fixed layout is needed; [tool.asl] of pyproject.toml says where things are):

    <component>/
      pyproject.toml          [tool.asl] + [tool.pytest.ini_options] (pythonpath = ["."]: lib is not installed)
      asl-ui.bat, asl-ui.sh, .vscode/tasks.json
      lib/project/            settings.py, types.py, channels.py, header.py, conditions.py, fixtures.py
      lib/icd/                messages.py (classes), instances.py (objects)
      lib/helpers/
      stations/sim.toml       every channel on the simulated UTS
      test_cases/conftest.py  pytest_plugins = ["lib.project.fixtures"]  (only here: pytest refuses it deeper)
      logs/

With variants (names, e.g. A and B) instead of instances.py and sim.toml:

      lib/project/variants.py the table: everything a variant does differently
      lib/icd/signals.py      the names the tests use, the same in every variant
      lib/icd/variant_a/      messages.py (classes), __init__.py (SignalsA: the messages under the common names)
      stations/sim_a.toml     one station per variant

    asl-ui new <folder> [--name N] [--channel ATTR=name:protocol:interface ...] [--variant A ...] [--no-example]

The same files are written by the page and by the command. A folder that has files is refused.
"""

from __future__ import annotations

__author__ = "İsmail Baysal"

import json
import re
import shutil
import subprocess
from pathlib import Path

from asl_testing.ui import header_edit, launcher

PROTOCOLS = ("rs422", "ethernet", "mil1553")
COPY_SKIP = {"logs", ".venv", "venv", "env", "__pycache__", ".git", ".pytest_cache", ".backup", ".source-backup",
             "node_modules", "build", "dist"}
SKELETON_SKIP = {"test_cases"}


class ScaffoldError(ValueError):
    pass


def default_channels() -> list:
    return [{"attr": "CONTROL", "name": "rs422.p0", "protocol": "rs422", "interface": 0}]


def _attr(name: str) -> str:
    a = re.sub(r"\W+", "_", name).strip("_").upper()
    return a if a and not a[0].isdigit() else f"CH_{a}"


def _check(name: str, channels: list) -> list:
    if not name or not re.fullmatch(r"[A-Za-z0-9_.\- ]+", name):
        raise ScaffoldError("name: letters, digits, _ - . and spaces")
    out, attrs, names, ifaces = [], set(), set(), set()
    for ch in channels or []:
        cname = str(ch.get("name") or "").strip()
        if not cname or any(c in cname for c in "\"'\\\n"):
            raise ScaffoldError(f"channel name {cname!r}")
        attr = str(ch.get("attr") or _attr(cname)).strip()
        if not attr.isidentifier():
            raise ScaffoldError(f"channel {cname}: {attr!r} is not a Python name")
        protocol = str(ch.get("protocol") or "rs422")
        if protocol not in PROTOCOLS:
            raise ScaffoldError(f"channel {cname}: protocol {protocol!r} ({', '.join(PROTOCOLS)})")
        iface = int(ch.get("interface") or 0)
        for seen, key in ((attrs, attr), (names, cname), (ifaces, (protocol, iface))):
            if key in seen:
                raise ScaffoldError(f"channel {cname}: {key} twice")
            seen.add(key)
        out.append({"attr": attr, "name": cname, "protocol": protocol, "interface": iface})
    if not out:
        raise ScaffoldError("at least one channel")
    return out


def _check_variants(variants: list) -> list:
    """[(name, suffix of its folder, station and class)]"""
    out: list = []
    for raw in variants or []:
        name = str(raw).strip()
        if not re.fullmatch(r"[A-Za-z0-9_]+", name):
            raise ScaffoldError(f"variant {name!r}: letters, digits and _")
        if name.lower() in [suffix for _, suffix in out]:
            raise ScaffoldError(f"variant {name}: twice")
        out.append((name, name.lower()))
    return out


# ------------------------------------------------------------------------ files

PYPROJECT = '''[project]
name = "{pkg}"
version = "0.1.0"
description = "{name}: tests on asl_testing"
requires-python = ">=3.10"

# asl-ui (the interface) reads this; the tests make their Bench in lib/project/fixtures.py.
[tool.asl]
channels = "lib.project.channels:Channels"
projects = ["lib.project.header:ProjectBase"]
messages = ["lib.icd.messages", "lib.icd.instances"]
rules = "lib.project.rules:project_rules"
stations = "stations"
logs = "logs"
station = "sim"

[tool.pytest.ini_options]
pythonpath = ["."]                      # lib is imported from here: it is not installed with pip
testpaths = ["test_cases"]
addopts = "-p asl_testing.testing.pytest_plugin"
'''

GITIGNORE = """__pycache__/
*.pyc
logs/
stations/local.toml
stations/.backup/
.venv/
.pytest_cache/
"""

SETTINGS = '''"""Settings the classes of the project are defined with."""

ENDIAN = "little"       # byte order of every message and field type of the project
'''

TYPES = '''"""Field types of the project (length, counter, checksum ...)."""

from ctypes import c_uint8, c_uint16

from asl_testing import ChecksumType, CounterType, LengthType
from lib.project.settings import ENDIAN


class Length16(LengthType, endian=ENDIAN):
    """Length of the packet, filled in when it is sent."""
    _fields_ = [("value", c_uint16)]


class Counter8(CounterType, endian=ENDIAN):
    """Counter, one up at every send."""
    _fields_ = [("value", c_uint8)]


class CRC16(ChecksumType, endian=ENDIAN):
    """CRC-16/CCITT of the packet before it."""
    _fields_ = [("value", c_uint16)]

    def compute(self, data: bytes) -> int:
        crc = 0xFFFF
        for b in data:
            crc ^= b << 8
            for _ in range(8):
                crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
                crc &= 0xFFFF
        return crc
'''

HEADER_SKELETON = '''"""Header of the project and its families (edited in asl-ui: Bench → Proje → Header).

ProjectBase   byte order, header fields, default channel / direction / timing
families      the signature: the header fields a received packet is told apart by
"""

from asl_testing import BaseMessageStructure, Direction, Signature, Timing
from lib.project.channels import Channels
from lib.project.settings import ENDIAN
from lib.project.types import Counter8, Length16


class ProjectBase(BaseMessageStructure, endian=ENDIAN):
    pass
'''

CONDITIONS = '''"""Preconditions and events of the project (@precondition_def / @event_def). fixtures.py imports this module, so
the tests know the names.

    @precondition_def("operational")
    def operational(bench):
        bench.dut.ensure("OPERATIONAL")
"""

from asl_testing import event_def, precondition_def  # noqa: F401
'''

RULES = '''"""The rules every test is checked with, one list for every way the bench is opened.

fixtures.py gives them to Bench(rules=project_rules()), a BenchTestCase takes them as `rules = project_rules`, and
asl-ui finds them in [tool.asl] rules of pyproject.toml when it opens the bench itself. Rules of one test or class:
@rules(...) on it. A function, so that every bench gets rule objects of its own.
"""

from asl_testing.testing.rules import Rule, rule  # noqa: F401  (Periodic, Range, NotReceived ... are there too)


def project_rules() -> list:
    return []
'''


FIXTURES = '''"""pytest: one Bench for the whole run. test_cases/conftest.py loads this module (pytest_plugins).

ASL_STATION / ASL_LOG_DIR: given by asl-ui when it starts the run (the station selected there); else these.
"""

import os
from pathlib import Path

import pytest

from asl_testing import Bench
from asl_testing.ui.inbench import current_bench
import lib.project.conditions  # noqa: F401  (@precondition_def / @event_def of the project)
from lib.project.channels import Channels
from lib.project.header import ProjectBase
from lib.project.rules import project_rules

ROOT = Path(__file__).resolve().parents[2]
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs")
PROJECTS = [ProjectBase]


@pytest.fixture(scope="session")
def bench():
    """Opened bench (adapters + Comm); closed when the run ends. The message objects of lib/icd/instances.py stay
    registered (no clear_registry here). Run from asl-ui while its bench is open: that bench."""
    shared = current_bench()
    if shared is not None:
        yield shared                                                    # it belongs to the interface
        return
    # rules: every test; the same list as [tool.asl] rules, so the bench of asl-ui checks them too
    with Bench(STATION, Channels, PROJECTS, rules=project_rules(), log_dir=LOG_DIR) as b:
        yield b


@pytest.fixture(scope="class", autouse=True)
def each_class(bench, request):
    """Per test class (or module): its @after_event happens here, once; what it sets up is taken back at its end."""
    with bench.suite(request.cls):
        yield


@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    """Per test: bench.begin_test before (its @rules and @precondition too), bench.end_test after."""
    with bench.test(request.node):
        yield
'''

CONFTEST = '''"""Fixtures of the project: lib/project/fixtures.py. pytest takes pytest_plugins only in this conftest (the top one of
test_cases); a conftest in a subfolder imports what it needs: from lib.project.fixtures import *"""

pytest_plugins = ["lib.project.fixtures"]
'''


def _channels_py(channels: list) -> str:
    width = max(len(c["attr"]) for c in channels)
    rows = "\n".join(f'    {c["attr"]:<{width}} = Channel("{c["name"]}")' for c in channels)
    return f'''"""Channels of the project: logical names only. What carries them is in the station file (stations/*.toml)."""

from asl_testing import Channel, ChannelSet


class Channels(ChannelSet):
{rows}
'''


def _station(channels: list, variant: str = "") -> str:
    width = max(len(c["name"]) for c in channels) + 2
    rows = "\n".join(f'{json.dumps(c["name"]):<{width}} = {{ via = "sim", protocol = "{c["protocol"]}", '
                     f'interface = {c["interface"]} }}' for c in channels)
    chosen = f'\n# The variant of the device on this desk (lib/project/variants.py).\nvariant = "{variant}"\n' if variant else ""
    return f'''# Simulated desk: every channel on the simulated UTS (no device needed).
# Another desk: a copy of this file with via = "httpcom" / "serial" / "udp" (asl-ui: Bench → İstasyon dosyası).
{chosen}
[interfaces]
{rows}

[sim]
poll_interval = 0.005

[power]                                       # simulated power supply, in memory
type = "sim"
off_time = 0.2
[power.output.1]
voltage = 28.0
current = 3.0
'''


def _example(header: dict) -> dict:
    """lib/icd/messages.py, instances.py and test_cases/test_example.py for the header."""
    fams = [f["name"] for f in header.get("families") or []]
    base = fams[0] if fams else "ProjectBase"
    init = [f["name"] for f in header.get("fields") or [] if f.get("init")]
    args = ", ".join(f"0x{i + 1:04X}" for i in range(len(init)))
    messages = f'''"""Message definitions (ICD): a class per message, its payload fields; the header comes from its family."""

from ctypes import c_uint16

from lib.project.header import {base}
from lib.project.types import CRC16


class example_status({base}):
    """Example: a status the device sends."""
    _fields_ = [
        ("value",       c_uint16),
        ("checksum",    CRC16),
    ]
'''
    instances = f'''"""Message objects the tests and nodes use (an object of a class + its header values)."""

from lib.icd.messages import example_status

STATUS_ARGS = ({args}{"," if len(init) == 1 else ""})       # {", ".join(init) or "no constructor values"}
STATUS = example_status(*STATUS_ARGS)                       # RX: the status of the device
'''
    test = '''"""Example test on stations/sim.toml: the status is played into the simulated UTS as if the device sent it."""

from asl_testing import Direction
from asl_testing.testing.verify import verify_equal
from lib.icd.instances import STATUS, STATUS_ARGS
from lib.icd.messages import example_status


def device_sends(bench, msg) -> None:
    """Simulation only: msg arrives as if the device had sent it."""
    ch = msg.channel
    bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))


def test_status_arrives(bench):
    STATUS.has_new()
    device_sends(bench, example_status(*STATUS_ARGS, direction=Direction.TX, value=7))
    verify_equal(bench.comm.wait_new(STATUS, timeout=1.0), 1, "Status count")
    verify_equal(STATUS.value, 7, "Status value")
'''
    return {"lib/icd/messages.py": messages, "lib/icd/instances.py": instances, "test_cases/test_example.py": test}


def _variant_files(variants: list, channels: list, header: dict, example: bool) -> dict:
    """The table, the common names, and per variant its messages, its Signals and its station."""
    fams = [f["name"] for f in header.get("families") or []]
    base = fams[0] if fams else "ProjectBase"
    init = [f["name"] for f in header.get("fields") or [] if f.get("init")]
    args = ", ".join(f"0x{i + 1:04X}" for i in range(len(init)))
    rows = "\n".join(f'    "{name}": Variant(signals="lib.icd.variant_{low}:Signals{name}",\n'
                     f'                 values={{"answer_time": 1.0}}),' for name, low in variants)
    files = {"lib/project/variants.py": f'''"""The variants of the device: every difference between them is here. A station picks one: variant = "{variants[0][0]}".

values: what differs in numbers (limits, times); a test reads bench.values.answer_time. The same names in every variant.
dut= / rules= : a DUT class or rules of one variant only. base="{variants[0][0]}": like that variant, only what is written differs.
"""

from asl_testing import Variant

VARIANTS = {{
{rows}
}}
'''}
    groups = '''

class Status(RxGroup):
    """Example: a status the device sends."""
    value: int


class DeviceSignals(Signals):
    status: Status
''' if example else '''

class DeviceSignals(Signals):
    pass
'''
    files["lib/icd/signals.py"] = ('"""The names the tests use, the same in every variant: bench.signals.status.value."""\n\n'
                                   f"from asl_testing import {'RxGroup, Signals' if example else 'Signals'}\n{groups}")
    for name, low in variants:
        if example:
            files[f"lib/icd/variant_{low}/messages.py"] = f'''"""Message definitions (ICD) of variant {name}."""

from ctypes import c_uint16

from lib.project.header import {base}
from lib.project.types import CRC16


class status_{low}({base}):
    """Example: a status the device sends."""
    _fields_ = [
        ("value",       c_uint16),
        ("checksum",    CRC16),
    ]
'''
            imports = (f"from lib.icd.signals import DeviceSignals, Status\n"
                       f"from lib.icd.variant_{low}.messages import status_{low}\n")
            build = (f"self.status = Status(status_{low}({args}))"
                     f"        # {', '.join(init) or 'no constructor values'}\n"
                     f"        # a field with another name here: Status(..., names={{\"value\": \"its_name\"}})")
        else:
            files[f"lib/icd/variant_{low}/messages.py"] = f'"""Message definitions (ICD) of variant {name}."""\n'
            imports = "from lib.icd.signals import DeviceSignals\n"
            build = "pass"
        files[f"lib/icd/variant_{low}/__init__.py"] = f'''"""Variant {name}: its messages under the common names of lib/icd/signals.py."""

{imports}

class Signals{name}(DeviceSignals):
    def build(self):
        {build}
'''
        files[f"stations/sim_{low}.toml"] = _station(channels, name)
    if example:
        files["test_cases/test_example.py"] = '''"""Example test, the same on every variant: the simulated device sends its status (play), the test waits for it."""

from asl_testing.testing.verify import verify_equal, verify_true


def test_status_arrives(bench, signals):
    mark = bench.mark()
    signals.status.play(value=7)                            # simulation only: as if the device had sent it
    rec = signals.status.wait(value=7, timeout=bench.values.answer_time, after=mark)
    verify_true(rec is not None, "Status arrived")
    verify_equal(signals.status.value, 7, "Status value")
'''
    return files


EMPTY_ICD = {
    "lib/icd/messages.py": '"""Message definitions (ICD): a class per message, derived from a family of lib/project/header.py."""\n',
    "lib/icd/instances.py": '"""Message objects the tests and nodes use."""\n',
}


def render(name: str, channels: list, header: dict | None = None, example: bool = True,
           variants: list | None = None) -> dict:
    """{relative path: text} of a new project."""
    channels = _check(name, channels)
    chosen = _check_variants(variants or [])
    header = json.loads(json.dumps(header or header_edit.template(f"Channels.{channels[0]['attr']}")))
    if not header.get("channel"):
        header["channel"] = f"Channels.{channels[0]['attr']}"
    pkg = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"
    files = {
        "pyproject.toml": PYPROJECT.format(pkg=pkg, name=name.replace('"', "")),
        ".gitignore": GITIGNORE,
        "lib/__init__.py": "",
        "lib/project/__init__.py": "",
        "lib/icd/__init__.py": "",
        "lib/helpers/__init__.py": '"""Helper functions of the tests."""\n',
        "lib/project/settings.py": SETTINGS,
        "lib/project/types.py": TYPES,
        "lib/project/channels.py": _channels_py(channels),
        "lib/project/header.py": header_edit.edit_text(HEADER_SKELETON, {**header, "class": "ProjectBase"}),
        "lib/project/conditions.py": CONDITIONS,
        "lib/project/rules.py": RULES,
        "lib/project/fixtures.py": FIXTURES,
        "stations/sim.toml": _station(channels),
        "test_cases/conftest.py": CONFTEST,
        "logs/.gitkeep": "",
    }
    if not chosen:
        files.update(_example(header) if example else EMPTY_ICD)
        return files
    del files["stations/sim.toml"]
    files.update(_variant_files(chosen, channels, header, example))
    modules = ", ".join(f'"lib.icd.variant_{low}.messages"' for _, low in chosen)
    first = f"sim_{chosen[0][1]}"
    for path, old, new in (
            ("pyproject.toml", '["lib.icd.messages", "lib.icd.instances"]',
             f'[{modules}]\nvariants = "lib.project.variants:VARIANTS"'),
            ("pyproject.toml", 'station = "sim"', f'station = "{first}"'),
            ("lib/project/fixtures.py", '"sim.toml"', f'"{first}.toml"'),
            ("lib/project/fixtures.py", "import project_rules\n",
             "import project_rules\nfrom lib.project.variants import VARIANTS\n"),
            ("lib/project/fixtures.py", "    with Bench(STATION, Channels, PROJECTS, rules=project_rules(), log_dir=LOG_DIR) as b:",
             "    with Bench(STATION, Channels, PROJECTS, rules=project_rules(), variants=VARIANTS, log_dir=LOG_DIR) as b:"),
            ("lib/project/fixtures.py", """The message objects of lib/icd/instances.py stay
    registered (no clear_registry here). Run""", "The station picks the variant.\n    Run"),
            ("lib/project/fixtures.py", '@pytest.fixture(scope="class", autouse=True)', '''@pytest.fixture
def signals(bench):
    """The messages of the station's variant under the common names (lib/icd/signals.py)."""
    return bench.signals


@pytest.fixture(scope="class", autouse=True)''')):
        assert old in files[path], (path, old)
        files[path] = files[path].replace(old, new)
    return files


def _empty(folder: Path) -> bool:
    return not folder.exists() or (folder.is_dir() and not any(p for p in folder.iterdir() if p.name != ".git"))


def create(folder: Path, name: str, channels: list, header: dict | None = None, example: bool = True,
           git: bool = False, variants: list | None = None) -> dict:
    folder = Path(folder).expanduser().resolve()
    if not _empty(folder):
        raise ScaffoldError(f"{folder}: the folder has files (open it with Dosya → Aç)")
    files = render(name, channels, header, example, variants)
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    lines = launcher.init(folder)
    if git and shutil.which("git") and not (folder / ".git").exists():
        subprocess.run(["git", "init", "-q", str(folder)], check=False)
    return {"root": str(folder), "files": sorted(files), "launcher": lines}


def save_as(src: Path, dst: Path, skeleton: bool = False, name: str = "") -> dict:
    """A copy of the project without logs, local.toml, virtual environments, caches and backups."""
    src, dst = Path(src).resolve(), Path(dst).expanduser().resolve()
    if dst == src or src in dst.parents:
        raise ScaffoldError("the copy cannot go inside the project")
    if not _empty(dst):
        raise ScaffoldError(f"{dst}: the folder has files")
    skip = COPY_SKIP | (SKELETON_SKIP if skeleton else set())
    copied = []

    def ignore(folder, names):
        rel = Path(folder).resolve().relative_to(src)
        out = {n for n in names if n in skip or n.endswith(".pyc")}
        if rel.as_posix() == "stations":
            out.add("local.toml")
        return out

    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    for p in dst.rglob("*"):
        if p.is_file():
            copied.append(p.relative_to(dst).as_posix())
    if skeleton:
        (dst / "test_cases").mkdir(exist_ok=True)
        if (src / "test_cases" / "conftest.py").is_file():
            shutil.copy2(src / "test_cases" / "conftest.py", dst / "test_cases" / "conftest.py")
            copied.append("test_cases/conftest.py")
    if name:
        py = dst / "pyproject.toml"
        if py.is_file():
            pkg = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"
            text = py.read_text(encoding="utf-8")
            text = re.sub(r'(?m)^(name\s*=\s*)"[^"]*"', lambda m: f'{m.group(1)}"{pkg}"', text, count=1)
            py.write_text(text, encoding="utf-8")
    return {"root": str(dst), "files": sorted(copied)}


# ------------------------------------------------------------------------ open / link

def inspect(folder: Path) -> dict:
    """What a folder holds for Dosya → Aç: pyproject, [tool.asl], and the candidates of a link."""
    from asl_testing.ui.project import read_toml          # noqa: PLC0415
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise FileNotFoundError(str(folder))
    py = folder / "pyproject.toml"
    tool = {}
    if py.is_file():
        try:
            tool = read_toml(py).get("tool", {}).get("asl", {})
        except ValueError:
            tool = {}
    return {"root": str(folder), "name": folder.name, "pyproject": py.is_file(), "tool_asl": tool,
            "ready": bool(tool.get("channels") and tool.get("projects")),
            "candidates": candidates(folder) if not tool.get("channels") else {}}


def candidates(folder: Path, limit: int = 400) -> dict:
    """Classes and folders a link can point at, found with ast (nothing is imported)."""
    import ast                                            # noqa: PLC0415
    out = {"channels": [], "projects": [], "messages": [], "rules": [], "variants": [], "folders": [], "classes": [],
           "duts": [], "nodes": []}
    seen = 0
    for path in sorted(folder.rglob("*.py")):
        rel = path.relative_to(folder)
        if any(part in COPY_SKIP or part.startswith(".") for part in rel.parts) or seen > limit:
            continue
        seen += 1
        module = ".".join(rel.with_suffix("").parts)
        if module.endswith(".__init__"):
            module = module[: -len(".__init__")]
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        has_message = False
        for n in tree.body:
            if (isinstance(n, ast.FunctionDef) and "rules" in n.name.lower()
                    and not rel.name.startswith(("test_", "conftest"))):
                out["rules"].append(f"{module}:{n.name}")       # a function that returns the project's rules
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict) and n.value.values and all(
                    isinstance(v, ast.Call) and getattr(v.func, "id", getattr(v.func, "attr", "")) == "Variant"
                    for v in n.value.values):
                out["variants"].append(f"{module}:{getattr(n.targets[0], 'id', '')}")     # {"A": Variant(...), ...}
            if not isinstance(n, ast.ClassDef):
                continue
            bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in n.bases}
            if "ChannelSet" in bases:
                out["channels"].append(f"{module}:{n.name}")
            if "BaseMessageStructure" in bases:
                out["projects"].append(f"{module}:{n.name}")
            if "Dut" in bases and not rel.name.startswith(("test_", "conftest")):
                out["duts"].append(f"{module}:{n.name}")        # a class that follows the device ([dut] class)
            if "Node" in bases and not rel.name.startswith(("test_", "conftest")):
                out["nodes"].append(f"{module}:{n.name}")       # a simulated unit ([nodes] name = class)
            infrastructure = "BaseMessageStructure" in bases or any(b.endswith("Type") for b in bases)
            if bases and not infrastructure and "_fields_" in {t.id for s in n.body if isinstance(s, ast.Assign)
                                                               for t in s.targets if isinstance(t, ast.Name)}:
                has_message = True
                out["classes"].append(n.name)
        if has_message and not rel.name.startswith(("test_", "conftest")):
            out["messages"].append(module)
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if p.is_dir() and not any(part in COPY_SKIP or part.startswith(".") for part in rel.parts) and len(rel.parts) <= 3:
            if any(p.glob("*.toml")):
                out["folders"].append(rel.as_posix())
    return out


def link(folder: Path, settings: dict) -> dict:
    """Writes [tool.asl] into pyproject.toml (made if there is none); the rest of the file stays as it is."""
    folder = Path(folder).expanduser().resolve()
    keys = ("channels", "projects", "messages", "rules", "variants", "stations", "logs", "station")
    clean = {}
    for k in keys:
        v = settings.get(k)
        if v in (None, "", []):
            continue
        if k in ("projects", "messages"):
            v = [str(x).strip() for x in (v if isinstance(v, list) else [v]) if str(x).strip()]
        else:
            v = str(v).strip()
        clean[k] = v
    for k in ("channels", "projects"):
        if not clean.get(k):
            raise ScaffoldError(f"{k} is needed")
    py = folder / "pyproject.toml"
    text = py.read_text(encoding="utf-8") if py.is_file() else ""
    block = "[tool.asl]\n" + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in clean.items())
    try:
        import tomlkit                                     # noqa: PLC0415
        doc = tomlkit.parse(text)
        tool = doc.setdefault("tool", tomlkit.table(is_super_table=True))
        asl = tomlkit.table()
        for k, v in clean.items():
            asl[k] = v
        tool["asl"] = asl
        new = tomlkit.dumps(doc)
    except ImportError:
        if re.search(r"(?m)^\[tool\.asl\]", text):
            new = re.sub(r"(?ms)^\[tool\.asl\]\n.*?(?=^\[|\Z)", block + "\n", text, count=1)
        else:
            new = text.rstrip("\n") + ("\n\n" if text.strip() else "") + block
    if py.is_file():
        shutil.copy2(py, py.with_suffix(".toml.bak"))
    py.write_text(new, encoding="utf-8")
    return {"root": str(folder), "tool_asl": clean}


def object_modules(folder: Path, class_names, limit: int = 400) -> list:
    """Modules whose top level makes objects of these classes (x = comut(...)), found with ast (nothing is imported)."""
    import ast                                            # noqa: PLC0415
    names, found, seen = set(class_names), [], 0
    for path in sorted(Path(folder).rglob("*.py")):
        rel = path.relative_to(folder)
        if any(part in COPY_SKIP or part.startswith(".") for part in rel.parts) or rel.name.startswith(("test_", "conftest")):
            continue
        seen += 1
        if seen > limit:
            break
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        for n in tree.body:
            value = getattr(n, "value", None)
            if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(value, ast.Call) and \
                    getattr(value.func, "id", getattr(value.func, "attr", "")) in names:
                module = ".".join(rel.with_suffix("").parts)
                found.append(module[: -len(".__init__")] if module.endswith(".__init__") else module)
                break
    return found


def add_messages(folder: Path, modules) -> dict:
    """Adds modules to [tool.asl] messages of pyproject.toml; the rest of the file stays as it is (a copy in .bak)."""
    from asl_testing.ui.project import read_toml          # noqa: PLC0415
    folder = Path(folder).expanduser().resolve()
    py = folder / "pyproject.toml"
    if not py.is_file():
        raise ScaffoldError("pyproject.toml not found")
    tool = read_toml(py).get("tool", {}).get("asl")
    if tool is None:
        raise ScaffoldError("pyproject.toml has no [tool.asl]: link the project first (Dosya → Aç)")
    new = [str(m).strip() for m in modules if re.fullmatch(r"[A-Za-z_][\w.]*", str(m).strip())]
    if not new:
        raise ScaffoldError("modules: module names (lib.icd.messages) expected")
    old = list(tool.get("messages") or [])
    merged = old + [m for m in new if m not in old]
    text = py.read_text(encoding="utf-8")
    line = f"messages = {json.dumps(merged, ensure_ascii=False)}"
    head = re.search(r"(?m)^\[tool\.asl\][ \t]*\n", text)
    end = re.search(r"(?m)^\[", text[head.end():]) if head else None
    stop = head.end() + end.start() if end else len(text)
    block = text[head.end():stop]
    if re.search(r"(?m)^messages\s*=", block):
        block = re.sub(r"(?ms)^messages\s*=\s*\[.*?\][ \t]*$", line, block, count=1)
    else:
        block = line + "\n" + block
    shutil.copy2(py, py.with_suffix(".toml.bak"))
    py.write_text(text[:head.end()] + block + text[stop:], encoding="utf-8")
    return {"messages": merged, "added": [m for m in new if m not in old]}


__all__ = ["ScaffoldError", "add_messages", "candidates", "create", "default_channels", "inspect", "link", "object_modules", "render", "save_as"]
