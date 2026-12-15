"""asl_testing: message model and HttpCom communication for test code.

Tests and project definitions import everything from here:

    from asl_testing import Comm, BaseMessageStructure, Timing, Direction, ChannelSet

Folders (each uses only the ones above it in this list; old module paths still work, see _compat.py):
    message/     message model
    channel/     channels, framing
    events/      event types, event bus
    runtime/     transport, RX sink and watchdog, dispatcher, TX scheduler
    adapter/     Adapter (what the core needs); httpcom/ (HttpComAdapter, fake, real, embedded service), link/ (serial, UDP)
    comm.py      Comm, the entry point (unchanged)
    station/     station files (toml), vias (adapter kinds), `asl station`; settings.py: [tool.asl] settings of a run
    psu/         power supply models (one file per model)
    bench/       the test station and what is on it
        bench.py   Bench: projects, adapters, power, DUT, nodes, rules; opened once, reset between tests
        run.py     the shared bench of a run (pytest and unittest use the same one)
        power.py   power of the DUT (PsuPower, ManualPower, SwitchPower); manual.py: operator steps (popups)
        dut.py     device under test: state machine (OFF .. OPERATIONAL), heartbeat, BIT, ensure, phases
        node.py    simulated units of a bench (Node, @on); scope.py: bench.for_suite() / for_run()
    signals/     bench.signals: one model of the DUT's interface over every variant's messages
    testing/     what a test is written with
        testcase.py  BenchTestCase, HardwareTestCase (unittest)
        checks.py    check / expect / require / verify / measure: recorded, soft; strict.py: standard rules
        marks.py     @use_rules, @allow, @precondition, @variant; preconditions.py: power_on, dut_state
        rules.py     rules checked in the background of a test (RuleEngine, Counter, Periodic ...)
        spec.py      @spec; trace.py: what a test did (sends, waits, checks), step(title, requirements)
    report/      run outputs: run_report.py (report.json, results.jsonl, test folders), html.py + template.html
                 (report.html), live.py (live.jsonl), bench_info.py (Ortam tab), unittest_runner.py (asl unittest)
    services/    CSV log, error log, monitor
    ui/          asl ui (web interface)
    pytest_plugin.py  the only module that knows pytest (-p asl_testing.pytest_plugin)
    cli.py       the asl command
"""

__author__ = "İsmail Baysal"
__version__ = "2.1.dev3"

# comm first: it imports the layers below; the rest only re-exports names
from asl_testing.comm import Comm

from asl_testing.bench.bench import Bench
from asl_testing import _compat  # noqa: F401  old module paths (asl_testing.dut, asl_testing.rules ...)
from asl_testing.testing import marks, rules, trace
from asl_testing.bench.manual import Manual
from asl_testing.testing.marks import PreconditionFailed, allow, precondition, use_rules, variant
from asl_testing.testing.preconditions import dut_state, power_on
from asl_testing.bench.node import Node, on
from asl_testing.bench.power import ManualPower, Power, PsuPower, SwitchPower
from asl_testing.psu import Cpx400dp, Genesys, N5700, Psu, PsuError, ScpiPsu, SimPsu, make_psu
from asl_testing.testing.rules import rule
from asl_testing.signals import (From, Group, Interface, Key, Last, NotInVariant, Signals, SignalsError, To,
                                 Variant, Window, check_signals)
from asl_testing.testing.trace import step
from asl_testing.testing.checks import (THIS_CASE, CheckedTestCase, CheckError, CheckFailed, Logic, check,
                                        expect, measure, require, verify)
from asl_testing.testing import strict
from asl_testing.testing.testcase import BenchTestCase, HardwareTestCase
from asl_testing.testing.spec import Change, Kind, Level, Priority, Spec, Technique, spec

# message model
from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.fault import Fault
from asl_testing.message.fields import (AsciiType, ChecksumType, CounterType, FieldType, LengthType)
from asl_testing.message.history import MessageHistory, Record, case_mark
from asl_testing.message.signature import Signature
from asl_testing.message.timing import Direction, Timing

# channels and framing
from asl_testing.channel.channel import (Channel, ChannelSet, EthernetChannel, Link, Mil1553Channel, Rs232Channel,
                                         Rs422Channel, Rs485Channel)
from asl_testing.channel.framing import Envelope, FixedSplitter, Framing, LengthSplitter, Splitter, StreamSplitter

# protocol definitions of HttpCom (one class per protocol name)
from asl_testing.adapter.httpcom.protocols import (EthernetConfig, EthernetProtocol, InterfaceConfig, Mil1553Config,
                                               Mil1553Protocol, Protocol, Rs422Config, Rs422Protocol)

# events
from asl_testing.events.bus import EventBus, Subscriber
from asl_testing.events.types import (InvalidReceived, LinkError, MessageEvent, MessageReceived, MessageSent,
                                      RxOverflow, RxRestored, RxTimeout, UnknownReceived, WireReceived, WireSent)

# adapters
from asl_testing.adapter.base import Adapter, AdapterError, Polled, Received
from asl_testing.adapter.httpcom.adapter import HttpComAdapter
from asl_testing.adapter.httpcom.fake import FakeHttpComAdapter
from asl_testing.adapter.httpcom.real import RealHttpComAdapter
from asl_testing.adapter.link import LinkAdapter, SerialAdapter, SerialPort, Udp, UdpAdapter
from asl_testing.adapter.set import AdapterSet
from asl_testing.station import Station, StationError

# services
from asl_testing.services.errors import ErrorLog
from asl_testing.services.comm_logger import CommLogger
from asl_testing.services.monitor import MonitorService

__all__ = [
    "Comm", "Bench", "rules", "rule", "marks", "use_rules", "allow", "precondition", "PreconditionFailed",
    "power_on", "dut_state",
    "Manual", "Power", "PsuPower", "ManualPower", "SwitchPower", "Psu", "PsuError", "Cpx400dp", "Genesys", "N5700", "ScpiPsu", "SimPsu", "make_psu", "Node", "on", "trace", "step", "check", "expect", "require", "verify", "measure", "THIS_CASE", "case_mark", "Logic", "CheckError", "CheckFailed", "CheckedTestCase", "BenchTestCase", "HardwareTestCase", "strict", "spec", "Spec", "Change", "Kind", "Level", "Priority", "Technique", "BaseMessageStructure", "Signature", "Timing", "Direction",
    "FieldType", "LengthType", "CounterType", "ChecksumType", "AsciiType", "MessageHistory", "Record",
    "Channel", "ChannelSet", "Link", "EthernetChannel", "Rs232Channel", "Rs422Channel", "Rs485Channel",
    "Mil1553Channel",
    "Framing", "Envelope", "Splitter", "StreamSplitter", "LengthSplitter", "FixedSplitter", "Protocol", "Received", "EthernetProtocol", "Rs422Protocol", "Mil1553Protocol",
    "InterfaceConfig", "EthernetConfig", "Rs422Config", "Mil1553Config",
    "Fault", "EventBus", "Subscriber", "MessageEvent", "MessageReceived", "MessageSent", "InvalidReceived",
    "UnknownReceived", "RxTimeout", "RxRestored", "RxOverflow", "LinkError", "WireReceived", "WireSent",
    "Adapter", "AdapterError", "Polled", "HttpComAdapter", "FakeHttpComAdapter", "RealHttpComAdapter",
    "AdapterSet", "Station", "StationError", "LinkAdapter", "SerialAdapter", "SerialPort", "UdpAdapter", "Udp",
    "ErrorLog", "CommLogger", "MonitorService",
]
