"""Bench: a test station described in one place: projects, adapters, and how they are set up.

The bench says what the station is and how it is opened; the test says what is done. The same test runs on
another bench (simulation, a lab with the real HttpCom) without a change. A bench does not know pytest.

    class SimBench(Bench):                          # benches/sim.py
        name = "sim"
        projects = [ProjectBase]
        def create_adapters(self):
            return {"httpcom": FakeHttpComAdapter(channels=MyChannels)}

    bench = SimBench()
    bench.open()                                    # adapter + Comm (the adapter starts reading)
    bench.reset()                                   # before each test: clean state
    bench.comm.send(...)
    result = bench.rules.finish()                   # after a test: rule violations (LinkError, invalid ...)
    bench.close()

Opened once for a test run (session); reset() gives every test a clean state on the same opened Comm. It
takes back only what a test made: its periodic sends stopped, its messages dropped from the registry, its
subscribers removed, unknown frames and RX timeout marks dropped, nodes back to their default behaviour,
on_reset() of the bench (e.g. the fake HttpCom forgets what it holds). What the bench made at open stays: its
services, the messages and periodic sends of its nodes (keep_message, keep_sending), so they go on between tests.

Parts of a bench (each one made by a create_* / hook the bench writes; all optional but create_adapters()):
    bench.comm      Comm on the adapter (create_adapters(), or the station file)
    bench.rules     rule engine (default_rules(): every test)
    bench.manual    operator steps and questions (create_manual(): popups of the lab; default: console)
    bench.power     power of the DUT: on / off / cycle (create_power(): PsuPower, SwitchPower;
                    default: ManualPower(bench.manual), the operator switches it)
    bench.node(n)   simulated units (nodes(): asl_testing/node.py)
    bench.dut       device under test (create_dut(): asl_testing/dut.py), None if there is none

Reset scope: a test class may set reset = "class": the bench is reset once before the class (setUpClass, a
pytest class), every test of it only begins with begin_test(): its rules begin, and end_test() takes back only
what that test started. The tests of the class share messages, history and what setUpClass started.

Which subscribers belong to a test: the ones added between reset() / begin_test() and end_test(). Everything set up outside
a test (a session fixture, setUpClass, conftest: CommLogger, ErrorLog, Monitor) stays for the run. A test that
starts a service for the whole run registers it: bench.service(CommLogger(comm, path)) (closed by close()).

    bench.reset()                                   # test starts: subscribers from now on belong to it
    ...                                             # test
    bench.end_test()                                # test ends: its subscribers are removed

Benches are registered by name when their module is imported (Bench.find("sim")); load(modules) imports
them. DUT: create_dut() (asl_testing/dut.py), its power: create_power().

Which adapter carries a channel, two ways (the project and the tests are the same in both):

    1. Station file (stations/<name>.toml, asl_testing/station/): one line per logical interface with what
       carries it (via) and its settings; the bench builds one adapter per via. pytest --station=lab2,
       unittest ASL_STATION=lab2; the class default: station = "lab2".

           "rs422.0"    = { via = "serial", com = "COM5", baudrate = 115200 }
           "ethernet.1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }

    2. Classic: the bench class writes create_adapters() (pytest --bench=lab2, unittest use_bench(Lab2Bench)):

    class Lab2Bench(Bench):                         # no HttpCom: USB Moxa + UDP
        def create_adapters(self):
            return {"moxa": SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200)}),
                    "udp":  UdpAdapter({MyChannels.DIAG: Udp(("0.0.0.0", 5001), ("192.168.1.50", 5000))})}

With more than one adapter the bench puts them in an AdapterSet (asl_testing/adapter/set.py), which routes
every channel to its adapter; Comm, messages and tests do not change.

    bench.adapter                       # the set (or the only adapter)
    bench.adapters_by_name["moxa"]      # one adapter (station file: by via, "serial", "udp", "httpcom")
    bench.adapter.adapter_of(MyChannels.CONTROL)

Before it opens anything, a bench with a station file checks the file against the project's channels and
asks ready() (HttpCom runs, its INI is in sync); if not, it stops with "run: asl-station apply <name>".

The bench connects Comm to the trace (asl_testing/trace.py) once at open: actions and link problems of a
test are recorded without code in the test. It also holds the rule engine (bench.rules, asl_testing/rules.py):
default_rules() are checked in every test, reset() begins the rules of a test, the runner calls
bench.rules.finish() after the test body.

Shared bench of a test run (pytest plugin and the unittest base use the same one):
    use_bench("lab1", ["benches.sim", "benches.lab1"])   # pytest: from --bench and asl_benches
    shared_bench()                                       # opened at the first call; ASL_BENCH / ASL_BENCHES
    close_shared_bench()                                 # if use_bench was not called
"""

__author__ = "İsmail Baysal"

import atexit
import importlib
import logging
import os
import threading
from typing import Iterable, Optional, Sequence

from asl_testing import trace
from asl_testing.dut import Dut
from asl_testing.manual import Manual
from asl_testing.node import Node
from asl_testing.power import ManualPower, Power, PsuPower
from asl_testing.psu import defaults as psu_defaults, make_psu, switched
from asl_testing.rules import ExtraBytes, Integrity, LinkOk, NoUnknown, Rule, RuleEngine
from asl_testing.adapter.base import Adapter
from asl_testing.adapter.set import AdapterSet
from asl_testing.station import Station, StationError, channels_of, ready
from asl_testing.station.file import default_station, import_object
from asl_testing.signals import Signals
from asl_testing.comm import Comm
from asl_testing.message.base import BaseMessageStructure


class Bench:
    name: str = ""                                          # name to select the bench with (Bench.find)
    projects: Sequence[type[BaseMessageStructure]] = ()
    check_interval: float = 0.01                            # seconds between two RX timeout checks of Comm
    channels = None                                         # ChannelSet of the projects (default: from messages)
    station = ""                                            # station file when none is selected (default only)
    check_station = True                                    # open(): stop if the station is not ready
    signals = None                                          # Interface (or "module:Name") of bench.signals
    variant = ""                                            # variant of the DUT (the station's variant = wins)

    _registry: dict[str, type["Bench"]] = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.name:
            Bench._registry[cls.name] = cls

    @classmethod
    def find(cls, name: str) -> type["Bench"]:
        """Bench class registered under name; KeyError lists the known names."""
        try:
            return Bench._registry[name]
        except KeyError:
            raise KeyError(f"no bench {name!r}; known: {', '.join(sorted(Bench._registry)) or 'none'} "
                           f"(benches are known once their module is imported: Bench.load)") from None

    @staticmethod
    def load(modules: Iterable[str]) -> None:
        """Imports the modules of the benches (e.g. "benches.sim"), so they are registered by name."""
        for module in modules:
            importlib.import_module(module)

    def __init__(self, logger=None, station=None):
        self.log = logger or logging.getLogger(__name__)
        # station file: the argument, else ASL_STATION (pytest --station), else the class default; loaded by open()
        self._station_choice = station or run_station() or type(self).station or None
        self.station: Optional[Station] = None              # the loaded file (asl_testing/station/), after open()
        self.logger = logger
        self.comm: Optional[Comm] = None
        self.adapters_by_name: dict[str, Adapter] = {}
        self._own: set = set()                              # subscribers kept by reset (bench, keep, service)
        self._before_test: Optional[set] = None             # subscribers at reset(); None: no test running
        self.end_problems: list[str] = []                   # what the last end_test() could not take back
        self._sends_before: set = set()                     # periodic sends running at begin_test()
        self._services: list = []                           # closed by close() (bench.service)
        self.threads: set = set()                           # threads started by open() (reading, watchdog)
        self.rules: Optional[RuleEngine] = None             # rules of the tests (asl_testing/rules.py)
        self.dut: Optional[Dut] = None                      # device under test (asl_testing/dut.py)
        self.manual: Optional[Manual] = None                # operator steps (asl_testing/manual.py)
        self.power: Optional[Power] = None                  # power of the DUT (asl_testing/power.py)
        self._nodes: dict[str, Node] = {}                   # simulated units by name (asl_testing/node.py)
        self._kept: dict[int, object] = {}                  # messages kept between tests (keep_message)
        self._sending: dict[int, object] = {}               # periodic sends of the whole run (keep_sending)
        self._interface = None                              # Interface of the signals (asl_testing/signals/)
        self.signals: Optional[Signals] = None              # the variant's signals after open() (bench.signals)
        self.variant: str = type(self).variant              # the selected variant after open()

    # ---------------------------------------------------------------- to be written by a bench

    def create_adapters(self) -> dict[str, Adapter]:
        """Adapters of the station by name. Default: made from the station file (one per via of its lines).
        A classic bench writes it: return {"moxa": SerialAdapter({...}), "udp": UdpAdapter({...})}."""
        if self.station is None:
            raise NotImplementedError(f"{type(self).__name__}: no station file (--station / ASL_STATION / "
                                      f"station = ...) and no create_adapters()")
        return self.station.adapters(self.project_channels(), self)

    def adapters(self) -> dict[str, Adapter]:
        """Older name of create_adapters(); a bench that writes adapters() still works."""
        return self.create_adapters()

    def create_httpcom(self, channels: list, station: "Station") -> Adapter:
        """The HttpCom adapter for the lines with via = "httpcom". Default: RealHttpComAdapter with the client of
        [httpcom] client = "module:function" (function(settings) -> HttpClient), the configs and interface
        numbers of the lines; [httpcom] config_check = "apply" | "verify" | "none", ready_timeout = 30 (s, INIT)."""
        spec = station.httpcom.get("client")
        if not spec:
            raise NotImplementedError(f"{type(self).__name__}.create_httpcom: give [httpcom] client = "
                                      f"\"module:function\" in the station file, or write create_httpcom")
        from asl_testing.adapter.httpcom.real import RealHttpComAdapter
        settings = station.httpcom
        return RealHttpComAdapter(station.import_(spec)(settings), channels=channels,
                                  configs=station.httpcom_configs(channels),
                                  interfaces=station.httpcom_interfaces(channels),
                                  config_check=settings.get("config_check", "apply"),
                                  ready_timeout=float(settings.get("ready_timeout", 30)))

    def project_channels(self) -> list:
        """Channels of the projects: Bench.channels, the station's channels = ..., or the channels their
        message classes name."""
        if self.channels is not None:
            found = list(self.channels.all()) if hasattr(self.channels, "all") else list(self.channels)
        elif self.station is not None and self.station.data.get("channels"):
            found = self.station.channels()
        else:
            found = channels_of(self.projects)
        if self._interface is not None:                     # the other variants' lines are not on this station
            foreign = self._interface.foreign_channels(self.variant)
            found = [ch for ch in found if ch not in foreign]
        return found

    def default_rules(self) -> list[Rule]:
        """Rules of every test on this bench (default: no invalid / unknown packet, extra bytes warned, link OK)."""
        return [Integrity(), ExtraBytes(), NoUnknown(), LinkOk()]

    def baseline(self) -> dict:
        """What the report's baseline adds for this bench, after it is opened: e.g. {"sut_id": "DEV 1.4.2",
        "icd": "ICD-7 rev C", "rig": "LAB-1"} (read from the DUT). Default: nothing."""
        return {}

    def describe(self) -> dict:
        """What the bench is made of, for the report (report.json run.bench_info, Ortam of report.html): class,
        station file, variant, projects, channels with their adapter and line, adapters, power, DUT, nodes,
        operator, rules. Secrets of the station file (password, token ...) are left out."""
        def kind(obj) -> str:
            return type(obj).__name__ if obj is not None else ""

        out = {"class": f"{type(self).__module__}.{type(self).__qualname__}", "name": self.name}
        if self.variant:
            out["variant"] = self.variant
        if self._interface is not None:
            out["signals"] = getattr(self._interface, "name", "") or kind(self._interface)
        if self.station is not None:
            out["station"] = {"name": self.station.name, **({"file": str(self.station.path)} if self.station.path
                                                              else {})}
        out["projects"] = [p.__name__ for p in self.projects]
        adapter = self.comm.adapter if self.comm is not None else None
        channels = []
        for ch in self.project_channels():
            entry = {"name": ch.name or str(ch), "interface": ch.key, "link": str(ch.link) if ch.link else ""}
            if isinstance(adapter, AdapterSet):
                try:
                    entry["adapter"] = adapter.name_of(ch)
                except Exception:                           # a channel no adapter carries
                    entry["adapter"] = ""
            elif self.adapters_by_name:
                entry["adapter"] = next(iter(self.adapters_by_name))
            if self.station is not None and ch.key in getattr(self.station, "lines", {}):
                entry["line"] = _public(self.station.lines[ch.key])
            channels.append(entry)
        out["channels"] = channels
        out["adapters"] = {name: kind(a) for name, a in self.adapters_by_name.items()}
        if self.power is not None:
            power = {"type": kind(self.power)}
            if isinstance(self.power, PsuPower):
                power["psu"] = kind(self.power.psu)
                if self.power.outputs:
                    power["outputs"] = list(self.power.outputs)
            if self.station is not None and self.station.power:
                power["settings"] = _public({k: v for k, v in self.station.power.items() if not isinstance(v, dict)})
            out["power"] = power
        if self.dut is not None:
            out["dut"] = {"type": kind(self.dut)}
        out["nodes"] = {name: kind(node) for name, node in self._nodes.items()}
        if self.manual is not None:
            out["manual"] = kind(self.manual)
        if self.rules is not None:
            out["rules"] = [r.name for r in self.rules.defaults]
        return out

    def create_dut(self) -> Optional[Dut]:
        """The DUT of the station (e.g. MyDut(self)), or None (default: no DUT)."""
        return None

    def create_manual(self) -> Manual:
        """Operator steps and questions: Manual(ask=popup_ok, confirm=popup_yes_no). Default: [manual] of the
        station file (ask / confirm = "module:function", or auto = true), else the console."""
        settings = self.station.manual if self.station is not None else None
        if settings:
            if settings.get("auto"):
                return Manual.auto()
            pick = {k: self.station.import_(settings[k]) for k in ("ask", "confirm") if settings.get(k)}
            return Manual(**pick)
        return Manual()

    def create_power(self) -> Power:
        """Power of the DUT: PsuPower(psu), SwitchPower(fn). Default: [power] of the station file (its supply,
        the outputs it switches and their values), else the operator (ManualPower(self.manual))."""
        settings = self.station.power if self.station is not None else None
        if settings:
            psu = make_psu(settings)
            return PsuPower(psu, outputs=switched(settings, psu.outputs), defaults=psu_defaults(settings),
                            off_time=settings.get("off_time", 1.0))
        return ManualPower(self.manual)

    def nodes(self) -> list[Node]:
        """Simulated units of the station, e.g. [MotorNode(self)] (default: none)."""
        return []

    def on_open(self) -> None:
        """After Comm is opened, before power, nodes and DUT: e.g. a simulated device, a periodic send of the
        whole run (self.keep_sending(msg)). Default: nothing."""

    def on_reset(self) -> None:
        """Called by reset() after the common clean up; a bench adds its own (default: nothing)."""

    # ---------------------------------------------------------------- open and close

    @property
    def adapter(self) -> Adapter:
        """The adapter of the bench."""
        return self.comm.adapter

    def open(self) -> "Bench":
        """Creates the adapters and Comm and opens Comm (the adapter starts reading). Opened already: nothing."""
        if self.comm is not None:
            return self
        self.station = self._load_station()
        if self.station is not None:
            if not self.projects:
                self.projects = self.station.projects()     # project = "module:Class" of the file
        self._select_variant()
        if self.station is not None:
            self.station.check(self.project_channels())     # before anything is opened
            if self.check_station and _run["check"] and os.environ.get("ASL_STATION_CHECK", "1") != "0":
                problems = ready(self.station)
                if problems:
                    raise StationError(f"station {self.station.name} is not ready: " + "; ".join(problems) +
                                       f"\n  run: asl-station apply {self.station.name}  (or check: asl-station "
                                       f"check {self.station.name}; skip this check: --no-station-check / "
                                       f"ASL_STATION_CHECK=0)")
        try:
            self._open_parts()
        except BaseException:
            self.log.error("bench %s did not open; what was opened is closed again", self.name or type(self).__name__)
            self._half_open = True                          # close() runs even if Comm was not made
            try:
                self.close()                                # a bench's own close() (its simulators) too
            except Exception:
                self.log.exception("closing the half opened bench failed")
            finally:
                self._half_open = False
            raise
        self.log.info("bench %s opened: %s", self.name or type(self).__name__, ", ".join(self.adapters_by_name))
        return self

    def _open_parts(self) -> None:
        """open() after the station checks; a failure is cleaned up by open() (_close_parts)."""
        legacy = type(self).adapters is not Bench.adapters      # a bench that still writes adapters()
        adapters = self.adapters() if legacy else self.create_adapters()
        if not adapters:
            raise ValueError(f"{type(self).__name__}.create_adapters() gave no adapter")
        self.adapters_by_name = dict(adapters)
        adapter = next(iter(adapters.values())) if len(adapters) == 1 else AdapterSet(adapters)
        comm = Comm(adapter, self.projects, poll_interval=self.check_interval, logger=self.logger)
        before = set(threading.enumerate())
        comm.open()
        self.threads = set(threading.enumerate()) - before
        self.comm = comm
        self._own = {comm.subscribe(kind, trace.on_event) for kind in trace.EVENTS}
        comm.action_listeners.append(trace.on_action)
        self.rules = RuleEngine(comm.bus, self.default_rules())
        self.rules.on_violation.append(trace.on_violation)
        self._own.add(comm.subscribe(object, self.rules.on_event))
        self.manual = self.create_manual()
        if self._interface is not None:
            self.signals = Signals(self._interface, self.variant, self)
        self.on_open()
        self.power = self.create_power()
        for node in self.nodes():
            self._nodes[node.name or type(node).__name__] = node
            node.attach()
        self.dut = self.create_dut()
        if self.dut is not None:
            self.dut.attach()
        if isinstance(self.signals, Signals):
            self.signals.opened()

    def _select_variant(self) -> None:
        """Interface and variant of bench.signals: [tool.asl] / station signals = "module:Name", variant = "B"
        (the class attributes are the defaults). Adds the projects of the variant's messages."""
        data = self.station.data if self.station is not None else {}
        spec = data.get("signals") or type(self).signals
        if spec is None:
            self.signals = None
            return
        iface = import_object(spec, self.station.root if self.station is not None else None) \
            if isinstance(spec, str) else spec
        variant = data.get("variant") or type(self).variant or ""
        if not variant:
            if len(iface.variants) != 1:
                raise StationError(f"bench {self.name or type(self).__name__}: give variant = one of "
                                   f"{', '.join(iface.variants)} (station file, [tool.asl] or Bench.variant)")
            variant = next(iter(iface.variants))
        iface.variant(variant)                              # unknown name: SignalsError
        iface.plans(variant)                                # mapping problems before anything is opened
        self._interface, self.variant = iface, variant
        projects = list(self.projects)
        for cls in iface.variant(variant).messages():
            root = next((k for k in cls.__mro__ if "_families" in k.__dict__), None)
            if root is not None and root not in projects:
                projects.append(root)
        self.projects = projects

    def _load_station(self) -> Optional[Station]:
        choice = self._station_choice
        if not choice:
            return None
        return choice if isinstance(choice, Station) else Station.load(choice, folder=_run["folder"])

    @classmethod
    def for_station(cls, station) -> "Bench":
        """The bench of a station file: its bench = "module:Class" (a Bench subclass), or a plain Bench."""
        st = station if isinstance(station, Station) else Station.load(station, folder=_run["folder"])
        klass = st.bench_class() or (Bench._registry.get(st.data.get("bench")) if st.data.get("bench") else None)
        return (klass or cls)(station=st)

    def close(self) -> None:
        """Stops the periodic sends and closes Comm (and the adapter). A part that fails to close is logged; the
        others are closed anyway (Comm and its ports always)."""
        if self.comm is None and not getattr(self, "_half_open", False):
            return
        self._close_parts()
        self.log.info("bench %s closed", self.name or type(self).__name__)

    def _close_parts(self) -> None:
        """Closes every part that is open, each on its own: one failing does not keep the others (a COM port)
        open. Also used by open() when it fails half way."""
        def step(what, fn):
            try:
                fn()
            except Exception:
                self.log.exception("bench %s: closing %s failed", self.name or type(self).__name__, what)

        if self.dut is not None:
            step("DUT", self.dut.close)
        for name, node in list(self._nodes.items()):
            step(f"node {name}", node.close)
        self._nodes.clear()
        self._kept.clear()
        self._sending.clear()
        if isinstance(self.signals, Signals):
            step("signals", self.signals.close)
        if self.comm is not None:
            step("periodic sends", self.comm.stop_all)
            step("Comm", self.comm.close)
        self.comm = None
        self._before_test = None
        for svc in reversed(self._services):                # after comm.close(): queued events are written
            step(type(svc).__name__, svc.close)
        self._services.clear()
        if self.power is not None:
            step("power", self.power.close)
        self.power = None
        self.dut = None
    def __enter__(self) -> "Bench":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- between tests

    def reset(self) -> None:
        """Clean state for the next test on the same opened Comm (see the module docstring)."""
        comm = self.comm
        self.end_test()                                     # the previous test did not call it: do it now
        self._stop_test_sends()
        for project in self.projects:                       # messages of the test go, the kept ones stay
            for reg in project.families():
                for msg in list(reg.all):
                    if id(msg) not in self._kept:
                        reg.remove(msg)
        for msg in self._kept.values():                     # a test may have replaced one: back
            if not msg._registered:
                msg._registry.add(msg)
        for msg in self._sending.values():                  # a test may have stopped one (stop_all): again
            if not comm.tx.is_running(msg):
                comm.tx.start(msg)
        for node in self._nodes.values():
            node.reset()
        if self.dut is not None:
            self.dut.on_reset()                             # its messages again; its state stays
        comm.dispatcher.unknown.clear()
        comm.rx.reset()
        if self.power is not None:
            self.power.reset()                              # supply values back to the station file
        if isinstance(self.signals, Signals):
            self.signals.reset()                            # outputs back to their values at open()
        self.on_reset()
        self.begin_test()

    def begin_test(self) -> None:
        """A test starts without a reset (reset = "class": the class was reset once): its rules begin, and what it
        starts from now on (subscribers, periodic sends) is taken back by end_test(); what is there stays."""
        self.rules.begin()
        self.adapter.begin_test()                           # filters / config the test changes go back
        if self.power is not None:
            self.power.begin_test()
        if isinstance(self.signals, Signals):
            self.signals.begin_test()
        self._before_test = set(self.comm.bus.subscribers())
        self._sends_before = {id(m) for m in self.comm.tx.running()}

    def end_test(self) -> None:
        """Takes back what the test started since reset() / begin_test(): its periodic sends, its subscribers;
        nodes go back to their defaults. The ones from before stay. No test running: nothing."""
        if self._before_test is None or self.comm is None:
            return
        before, self._before_test = self._before_test, None     # once, even if a step below fails
        problems = []

        def step(what, fn):
            try:
                fn()
            except Exception as error:
                self.log.exception("end of test: %s could not be taken back", what)
                problems.append(f"{what}: {error}")

        for msg in self.comm.tx.running():
            if id(msg) not in self._kept and id(msg) not in self._sends_before:
                self.comm.tx.stop(msg)
        for name, node in self._nodes.items():
            step(f"node {name}", node.reset)
        step("adapter (filters, config)", self.adapter.end_test)
        if self.power is not None:
            step("power", self.power.end_test)              # values the test changed go back
        if isinstance(self.signals, Signals):
            step("signals", self.signals.end_test)          # outputs back, periodics of the test stop
        bus = self.comm.bus
        for sub in bus.subscribers():
            if sub not in before and sub not in self._own:
                bus.unsubscribe(sub)
        self.end_problems = problems                        # what could not be taken back (logged)

    def node(self, name: str) -> Node:
        """A node of the bench by name: bench.node("motor").scenario = "no_answer"."""
        try:
            return self._nodes[name]
        except KeyError:
            raise KeyError(f"bench {self.name or type(self).__name__} has no node {name!r}; "
                           f"nodes: {', '.join(self._nodes) or 'none'}") from None

    def keep_message(self, msg) -> None:
        """A message of the bench (a node, on_open): reset() does not drop it and does not stop its periodic send."""
        self._kept[id(msg)] = msg

    def keep_sending(self, msg) -> None:
        """Starts a periodic send of the bench (a node, on_open) that goes on for the whole run, between tests too;
        reset() starts it again if a test stopped it."""
        self.keep_message(msg)
        self._sending[id(msg)] = msg
        self.comm.start(msg)

    def stop_sending(self, msg) -> None:
        """Stops a periodic send of the bench (keep_sending); reset() does not start it again."""
        self._sending.pop(id(msg), None)
        self.comm.stop(msg)

    def _stop_test_sends(self) -> None:
        for msg in self.comm.tx.running():
            if id(msg) not in self._kept:
                self.comm.tx.stop(msg)

    def keep(self, subscriber) -> None:
        """A subscriber that end_test() does not remove, even if a test added it."""
        self._own.add(subscriber)

    def service(self, svc):
        """A service for the whole run (CommLogger, ErrorLog ...): its subscriptions are kept, close() closes it
        after Comm. Returns svc: log = bench.service(CommLogger(bench.comm, "traffic.csv"))."""
        for sub in getattr(svc, "subscriptions", ()):
            self.keep(sub)
        self._services.append(svc)
        return svc

    def pause(self) -> None:
        """Stops the bench's Comm from sending and reading (its adapter is closed) while a test uses the same
        lines through a Comm of its own (BenchTestCase.own_comm): HttpCom empties its buffer on every GET, so two
        readers would split the packets; a serial port can be opened once. resume() opens it again."""
        comm = self.comm
        if comm is None or getattr(self, "_paused", False):
            return
        comm.tx.stop_thread()
        comm.rx.stop()
        comm.adapter.close()
        self._paused = True
        self.log.info("bench %s paused", self.name or type(self).__name__)

    def resume(self) -> None:
        """Opens the bench's adapter again and restarts its reading and periodic sends (after pause())."""
        comm = self.comm
        if comm is None or not getattr(self, "_paused", False):
            return
        before = set(threading.enumerate())
        comm.adapter.open(comm.rx.sink)
        comm.rx.start()
        comm.tx.start_thread()
        self.threads = {t for t in self.threads if t.is_alive()} | (set(threading.enumerate()) - before)
        self._paused = False
        self.log.info("bench %s resumed", self.name or type(self).__name__)

    def flush(self, timeout: float = 1.0) -> bool:
        """Waits until the subscribers have handled the events so far (before the records of a test are read)."""
        return self.comm.bus.flush(timeout) if self.comm is not None else True


# ---------------------------------------------------------------- shared bench of a test run

_shared: Optional[Bench] = None
_choice: Optional[tuple] = None
_run = {"station": None, "folder": None, "check": True}     # use_station() of the run (pytest --station ...)


def use_station(name=None, folder=None, check: bool = True) -> None:
    """Station file of the run (pytest --station, --stations-dir, --no-station-check); without a name the
    environment decides (ASL_STATION, ASL_STATIONS, ASL_STATION_CHECK=0)."""
    _run.update(station=name, folder=folder, check=check)


def run_station():
    """Station of the run: use_station(), else ASL_STATION, else None."""
    return _run["station"] or os.environ.get("ASL_STATION") or None


def use_bench(name, modules: Iterable[str] = (), default: bool = False) -> None:
    """Selects the bench of the run (before the first shared_bench()): a name (the modules are imported) or a
    Bench class (unittest: use_bench(Lab2Bench); its station: ASL_STATION or its class default).

    default=True: only if nothing selected it yet (pytest --bench, ASL_BENCH), e.g. the default of a project
    for plain unittest runs.
    """
    global _choice
    if default and (_choice is not None or os.environ.get("ASL_BENCH")):
        return
    _choice = (name, tuple(modules))


def shared_bench() -> Bench:
    """The opened bench of the run: opened at the first call (closed by close_shared_bench or at exit).

    Selected by: use_bench(BenchClass); else a station file (pytest --station, ASL_STATION): its bench or a
    plain Bench; else use_bench(name) / ASL_BENCH (name), ASL_BENCHES (modules, separated by spaces or commas).
    """
    global _shared
    if _shared is None:
        name, modules = _choice or (os.environ.get("ASL_BENCH", ""),
                                    tuple(os.environ.get("ASL_BENCHES", "").replace(",", " ").split()))
        if isinstance(name, type):                          # use_bench(Lab2Bench)
            _shared = name().open()
            atexit.register(close_shared_bench)
            return _shared
        station = run_station()
        if station:                                         # a station file: its bench (or a plain Bench)
            Bench.load(modules)
            _shared = Bench.for_station(station).open()
            atexit.register(close_shared_bench)
            return _shared
        station = default_station()                         # [tool.asl] station of pyproject.toml
        if station and not name:
            Bench.load(modules)
            _shared = Bench.for_station(station).open()
            atexit.register(close_shared_bench)
            return _shared
        if not name:
            raise RuntimeError("no bench selected: pytest --bench=<name> / --station=<name>, or ASL_BENCH=<name> "
                               "(and ASL_BENCHES)")
        Bench.load(modules)
        _shared = Bench.find(name)().open()
        atexit.register(close_shared_bench)
    return _shared


def opened_bench() -> Optional[Bench]:
    """The shared bench if it is opened, else None (does not open it)."""
    return _shared


def close_shared_bench() -> None:
    global _shared
    if _shared is not None:
        _shared.close()
        _shared = None


_SECRET = ("password", "passwd", "token", "secret", "api_key")


def _public(settings: dict) -> dict:
    """Settings without secrets (report)."""
    return {k: ("***" if any(w in str(k).lower() for w in _SECRET) else v) for k, v in settings.items()}
