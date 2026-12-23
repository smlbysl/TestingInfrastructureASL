"""asl_testing: message model and UTS communication for test code.

Tests and project definitions import everything from here:

    from asl_testing import Comm, BaseMessageStructure, Timing, Direction, ChannelSet

Sub-packages (each uses only the ones below it):
    bench.py     Bench: station + Comm, open / close
    station.py   Station: station file (toml) -> adapters, power
    power.py     PsuPower: bench.power on a power supply; psu/: the supplies (models, transports)
    comm.py      Comm, the entry point
    services/    CSV log, error log, monitor
    runtime/     transport, RX sink and watchdog, dispatcher, TX scheduler
    events/      event types, event bus
    adapter/     Adapter (what the core needs, reading), AdapterSet (several adapters at once);
                 adapter/uts: UtsAdapter, protocol definitions, fake; adapter/link: SerialAdapter, UdpAdapter
    channel/     channels, framing
    message/     message model
"""

__author__ = "İsmail Baysal"
__version__ = "2.1.dev3"

# comm first: it imports the layers below; the rest only re-exports names
from asl_testing.comm import Comm

# message model
from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.fields import (AsciiType, ChecksumType, CounterType, FieldType, LengthType)
from asl_testing.message.fault import Fault
from asl_testing.message.history import MessageHistory, Record
from asl_testing.message.signature import Signature
from asl_testing.message.timing import Direction, Timing

# channels and framing
from asl_testing.channel.channel import Channel, ChannelSet
from asl_testing.channel.framing import Envelope, Framing, LengthSplitter, Splitter, StreamSplitter

# protocol definitions of UTS (one class per protocol name of a UTS line)
from asl_testing.adapter.uts.protocols import EthernetProtocol, Mil1553Protocol, Protocol, Rs422Protocol

# events
from asl_testing.events.bus import EventBus, Subscriber
from asl_testing.events.types import (InvalidReceived, LinkError, MessageEvent, MessageReceived, MessageSent,
                                      RxOverflow, RxRestored, RxTimeout, UnknownReceived, WireReceived, WireSent,
                                      DutStateChanged, DutStateTooLong, BenchMarker)

# adapters
from asl_testing.adapter.base import Adapter, AdapterError, Polled, Received
from asl_testing.adapter.set import AdapterSet
from asl_testing.adapter.link import LinkAdapter, SerialAdapter, UdpAdapter
from asl_testing.adapter.uts.adapter import UtsAdapter
from asl_testing.adapter.uts.fake import FakeUtsAdapter

# station and bench
from asl_testing.bench.station import Station
from asl_testing.bench.bench import Bench
from asl_testing.bench.power import PsuPower
from asl_testing.bench.node import Node, on
from asl_testing.bench.group import Convert, RxGroup, TxGroup
from asl_testing.bench.signals import Signals
from asl_testing.bench.variants import Variant
from asl_testing.bench.dut import Dut, DutNotReady
from asl_testing.bench.manual import ManualPower
from asl_testing.testing.conditions import (ConditionFailed, EventRecord, after_event, event_def, precondition,
                                            precondition_def)
from asl_testing.testing.variant import variant
from asl_testing.testing.unittest_case import BenchTestCase, close_benches

# checks and the test log
from asl_testing.testing import log, verify
from asl_testing.testing.log import Check, DefaultSink, ExpansionSink, Sink
from asl_testing.testing.verify import (
    verify_equal, verify_not_equal, verify_in, verify_approx, verify_between, verify_less, verify_greater, verify_wait,
    verify_true, verify_false,
    soft_verify_equal, soft_verify_not_equal, soft_verify_in, soft_verify_approx, soft_verify_between,
    soft_verify_less, soft_verify_greater, soft_verify_true, soft_verify_false, soft_verify_wait)

from asl_testing.testing.rules import (
    Rule, MessageRule, RuleEngine, RuleError, rule, rules, Crc, ExtraBytes, UnknownPacket, LinkOk, Periodic,
    NotReceived, ReceivedWithin, RxTimeoutWarning, Counter, Range, InList)

# services
from asl_testing.services.errors import ErrorLog
from asl_testing.services.comm_logger import CommLogger
from asl_testing.services.monitor import MonitorService

from asl_testing.testing.spec import Spec, spec

__all__ = [
    "Spec",
    "spec",
    "BenchMarker",
    "Rule", "MessageRule", "RuleEngine", "RuleError", "rule", "rules", "Crc", "ExtraBytes", "UnknownPacket",
    "LinkOk", "Periodic", "NotReceived", "ReceivedWithin", "RxTimeoutWarning", "Counter", "Range", "InList",
    "log", "verify", "Check", "Sink", "DefaultSink", "ExpansionSink",
    "verify_equal", "verify_not_equal", "verify_in", "verify_approx", "verify_between", "verify_less", "verify_greater", "verify_true", "verify_false", "verify_wait",
    "soft_verify_equal", "soft_verify_not_equal", "soft_verify_in", "soft_verify_approx", "soft_verify_between", "soft_verify_less", "soft_verify_greater", "soft_verify_true", "soft_verify_false", "soft_verify_wait",
    "Comm", "BaseMessageStructure", "Signature", "Timing", "Direction",
    "FieldType", "LengthType", "CounterType", "ChecksumType", "AsciiType", "Fault", "MessageHistory", "Record",
    "Channel", "ChannelSet",
    "Framing", "Envelope", "Splitter", "StreamSplitter", "LengthSplitter", "Protocol", "Received", "EthernetProtocol", "Rs422Protocol", "Mil1553Protocol",
    "EventBus", "Subscriber", "MessageEvent", "MessageReceived", "MessageSent", "InvalidReceived",
    "UnknownReceived", "RxTimeout", "RxRestored", "RxOverflow", "LinkError", "WireReceived", "WireSent",
    "Adapter", "AdapterError", "AdapterSet", "LinkAdapter", "SerialAdapter", "UdpAdapter", "Polled", "UtsAdapter", "FakeUtsAdapter",
    "Station", "Bench", "Signals", "RxGroup", "TxGroup", "Convert", "Variant", "variant", "PsuPower", "Node", "on", "Dut", "DutNotReady", "ManualPower", "ConditionFailed", "EventRecord", "after_event",
    "event_def", "precondition", "precondition_def", "BenchTestCase", "close_benches", "DutStateChanged", "DutStateTooLong",
    "ErrorLog", "CommLogger", "MonitorService",
]
