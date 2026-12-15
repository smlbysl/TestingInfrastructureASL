"""Dut: the device under test and its life cycle, in one object.

The DUT keeps its state from its own messages (heartbeat, status, BIT). Tests and fixtures ask for a state
instead of building their preconditions: dut.ensure(State.OPERATIONAL). No wait loop in the test.

           power_on            first heartbeat       PBIT passed
   OFF ──────────────▶ BOOTING ─────────────▶ PBIT ─────────────▶ OPERATIONAL ◀──────┐
    ▲                     │ boot_timeout         │ PBIT failed         │ request_ibit  │ IBIT done
    │ power_off           ▼                      ▼                     ▼               │
    └──────────────── NO_RESPONSE             FAULT ◀── BIT failed ── IBIT_RUNNING ────┘
                   heartbeat stopped (from any state with a heartbeat) ──▶ LOST

A project writes what its messages mean (projects/<project>/dut.py):

    class MyDut(Dut):
        heartbeat = "status"                         # key of messages() whose packets show it is alive
        heartbeat_period = 0.1
        lost_after = 3                               # periods without a heartbeat: LOST
        boot_timeout = 5.0                           # power on -> OPERATIONAL

        def messages(self):                          # RX messages; made again after every bench reset
            return {"status": eos_status(DEST, SRC, 0x50)}

        def read_state(self, name, values):          # state from a packet; None: derived (see _derive)
            return {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 7: State.FAULT}.get(values.mode)

        def read_bit(self, name, values):            # BIT results in the packet
            return {"pbit": BitResult(done=values.pbit != 0, passed=values.pbit == 1)}

        def request_ibit(self):
            self.comm.send(eos_cmd(SRC, DEST, 0x51, direction=Direction.TX, command=1))

Power: power(on) calls bench.power.on() / off() (asl_testing/bench/power.py: a PSU, the operator, the simulated
device); a project may override it.

The bench creates the DUT (Bench.create_dut) and connects it (attach); its subscription belongs to the bench,
so reset() does not remove it, and its state lasts over tests. Every state change is published on the event
bus (DutStateChanged): the trace records it, rules can depend on it (when(lambda: dut.state is ...)).

Phases (PHASES): a test runs in a phase; enter_phase() makes the state the phase needs, leave_phase() cleans
up after it. The pytest plugin orders the tests by phase and calls these; this module does not know pytest.
"""

__author__ = "İsmail Baysal"

import enum
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

from asl_testing.events.types import DutStateChanged, MessageReceived


class State(enum.Enum):
    OFF = "OFF"
    BOOTING = "BOOTING"
    PBIT = "PBIT"
    OPERATIONAL = "OPERATIONAL"
    IBIT_RUNNING = "IBIT_RUNNING"
    FAULT = "FAULT"
    NO_RESPONSE = "NO_RESPONSE"             # powered, no heartbeat within boot_timeout
    LOST = "LOST"                           # heartbeat stopped


SILENT = (State.OFF, State.NO_RESPONSE, State.LOST)        # states without a heartbeat
RECOVER = (State.FAULT, State.NO_RESPONSE, State.LOST)     # ensure() power cycles from these


class DutNotReady(Exception):
    """The DUT did not reach the state a test needs (a precondition, not the tested behaviour: ERROR)."""


@dataclass(frozen=True)
class BitResult:
    done: bool = False
    passed: bool = False
    code: Optional[int] = None
    time: float = 0.0                       # host time it was read (set by the DUT)


@dataclass
class BootRecord:
    """Times of one power up (host time); durations from power on in as_dict()."""
    power_on: float
    first_heartbeat: Optional[float] = None
    pbit_done: Optional[float] = None
    operational: Optional[float] = None

    def as_dict(self) -> dict:
        return {f"{k}_s": round(v - self.power_on, 4) for k, v in asdict(self).items()
                if k != "power_on" and v is not None}


@dataclass(frozen=True)
class Transition:
    time: float
    old: State
    new: State
    reason: str


@dataclass(frozen=True)
class Phase:
    name: str
    enter: str                              # "off": power off; "operational": ensure(OPERATIONAL); "": nothing
    leave: str = ""                         # "power_cycle": recover after the test


PHASES = {
    "powerup": Phase("powerup", enter="off"),                         # the test powers the DUT and checks it
    "operational": Phase("operational", enter="operational"),
    "malfunction": Phase("malfunction", enter="operational", leave="power_cycle"),   # fault injection
}


class Dut:
    heartbeat: str = ""                     # key of messages(); "" = every DUT message is a heartbeat
    heartbeat_period: float = 0.1
    lost_after: float = 3                   # heartbeat periods without a packet: LOST
    boot_timeout: float = 5.0               # seconds from power on to OPERATIONAL

    def __init__(self, bench):
        self.bench = bench
        self.state = State.OFF
        self.bit: dict[str, BitResult] = {}
        self.boot: Optional[BootRecord] = None
        self.history: list[Transition] = []
        self.last_heartbeat: Optional[float] = None         # host time
        self.msgs: dict = {}
        self._keys: dict[tuple, str] = {}                   # (class, channel, signature) -> key of messages()
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ---------------------------------------------------------------- written by a project

    def messages(self) -> dict:
        """RX messages of the DUT by name (created here; again after every bench reset)."""
        raise NotImplementedError(f"{type(self).__name__}.messages()")

    def read_state(self, name: str, values) -> Optional[State]:
        """State from a packet of messages()[name]; None: derived from the heartbeat and the BIT results."""
        return None

    def read_bit(self, name: str, values) -> dict[str, BitResult]:
        """BIT results in a packet: {"pbit": BitResult(...), "cbit": ..., "ibit": ...}; {} if none."""
        return {}

    def power(self, on: bool) -> None:
        """Turns the DUT on / off (default: the bench's power)."""
        if on:
            self.bench.power.on()
        else:
            self.bench.power.off()

    def request_ibit(self) -> None:
        """Sends the IBIT command of the project."""
        raise NotImplementedError(f"{type(self).__name__}.request_ibit()")

    # ---------------------------------------------------------------- state

    @property
    def comm(self):
        return self.bench.comm

    @property
    def alive(self) -> bool:
        """A heartbeat came within lost_after periods."""
        last = self.last_heartbeat
        return last is not None and time.time() - last <= self.lost_after * self.heartbeat_period

    def wait_state(self, state: State, timeout: Optional[float] = None) -> float:
        """Waits until the DUT is in state; returns the seconds waited. DutNotReady with the history if not."""
        timeout = self.boot_timeout if timeout is None else timeout
        start = time.monotonic()
        with self._cond:
            if not self._cond.wait_for(lambda: self.state is state, timeout):
                raise DutNotReady(f"DUT not {state.value} within {timeout} s (now {self.state.value}); "
                                  f"last changes: {self._recent()}")
        return time.monotonic() - start

    def ensure(self, state: State = State.OPERATIONAL, timeout: Optional[float] = None) -> None:
        """Brings the DUT to state from wherever it is: OFF -> power on; FAULT / LOST / NO_RESPONSE -> power cycle;
        booting -> wait. DutNotReady if it does not get there."""
        if self.state is state:
            return
        if state is State.OFF:
            self.power_off()
            return
        if state is State.OPERATIONAL:
            if self.state is State.OFF:
                self.power_on()
            elif self.state in RECOVER:
                self.power_cycle()
        self.wait_state(state, timeout)

    # ---------------------------------------------------------------- power and BIT

    def power_on(self) -> None:
        with self._cond:
            self.boot = BootRecord(power_on=time.time())
            self.last_heartbeat = None
            self.bit = {}
        self.power(True)
        self._set(State.BOOTING, "power on")

    def power_off(self) -> None:
        self.power(False)
        with self._cond:
            self.last_heartbeat = None
        self._set(State.OFF, "power off")

    def power_cycle(self, off_time: float = 0.0) -> None:
        self.power_off()
        if off_time:
            time.sleep(off_time)
        self.power_on()

    def run_ibit(self, timeout: Optional[float] = None) -> BitResult:
        """Requests IBIT and waits for its result (back to OPERATIONAL, or FAULT)."""
        with self._cond:
            self.bit.pop("ibit", None)
        self._set(State.IBIT_RUNNING, "IBIT requested")
        self.request_ibit()
        return self.wait_bit("ibit", timeout)

    def wait_bit(self, name: str, timeout: Optional[float] = None) -> BitResult:
        timeout = self.boot_timeout if timeout is None else timeout
        with self._cond:
            if not self._cond.wait_for(lambda: self.bit.get(name, BitResult()).done, timeout):
                raise DutNotReady(f"{name} result not received within {timeout} s")
            return self.bit[name]

    # ---------------------------------------------------------------- phases

    def enter_phase(self, name: str, suite=None) -> None:
        """Makes the state the phase starts from (PHASES). powerup with a suite (the test group): powered off only
        before the first test of the group; its next tests go on from where the last one left the DUT (one power
        up, many tests on the same received history)."""
        phase = PHASES[name]
        if phase.enter == "off":
            if suite is not None:
                if self.__dict__.get("_powerup_suite") is suite:
                    return
                self._powerup_suite = suite
            self.power_off()
        elif phase.enter == "operational":
            self.ensure(State.OPERATIONAL)

    def leave_phase(self, name: str) -> None:
        if PHASES[name].leave == "power_cycle":
            self.power_cycle()

    # ---------------------------------------------------------------- connected by the bench

    def attach(self) -> None:
        """Subscribes to the packets (a subscription of the bench) and starts the heartbeat check."""
        self.bench.keep(self.comm.bus.subscribe(MessageReceived, self._on_packet, name="Dut"))
        self.on_reset()
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="Dut-heartbeat", daemon=True)
        self._thread.start()

    def on_reset(self) -> None:
        """The registry was cleared (bench reset): the messages are made again. The state stays."""
        self.msgs = self.messages()
        self._keys = {_key(m): name for name, m in self.msgs.items()}

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    # ---------------------------------------------------------------- internals

    def _on_packet(self, event) -> None:
        name = self._keys.get(_key(event.message))
        if name is None:
            return
        values = event.snapshot()
        now = event.host_time
        bits = {k: BitResult(v.done, v.passed, v.code, now) for k, v in self.read_bit(name, values).items()}
        new = self.read_state(name, values)
        with self._cond:
            if not self.heartbeat or name == self.heartbeat:
                self.last_heartbeat = now
                if self.boot is not None and self.boot.first_heartbeat is None:
                    self.boot.first_heartbeat = now
            self.bit.update(bits)
            if self.boot is not None and self.boot.pbit_done is None and self.bit.get("pbit", BitResult()).done:
                self.boot.pbit_done = now
            self._cond.notify_all()
        new = new or self._derive()
        if new is not None:
            self._set(new, f"{name} packet")

    def _derive(self) -> Optional[State]:
        """State without read_state: a failed BIT -> FAULT; IBIT done -> OPERATIONAL; heartbeat while starting
        -> PBIT, and OPERATIONAL once PBIT is done."""
        bit = self.bit
        if any(b.done and not b.passed for b in bit.values()):
            return State.FAULT
        if self.state is State.IBIT_RUNNING:
            return State.OPERATIONAL if bit.get("ibit", BitResult()).done else None
        if self.state in SILENT or self.state in (State.BOOTING, State.PBIT):
            return State.OPERATIONAL if bit.get("pbit", BitResult()).done else State.PBIT
        return None

    def _set(self, new: State, reason: str) -> None:
        with self._cond:
            old = self.state
            if new is old:
                return
            self.state = new
            now = time.time()
            self.history.append(Transition(now, old, new, reason))
            if new is State.OPERATIONAL and self.boot is not None and self.boot.operational is None:
                self.boot.operational = now
            boot = self.boot.as_dict() if new is State.OPERATIONAL and self.boot is not None else None
            self._cond.notify_all()
        if self.comm is not None:
            self.comm.bus.publish(DutStateChanged(old.value, new.value, reason, now, boot))

    def _watch(self) -> None:
        """Heartbeat check: BOOTING without a heartbeat -> NO_RESPONSE; heartbeat stopped -> LOST."""
        while not self._stop.wait(self.heartbeat_period / 2):
            with self._cond:
                state, last, boot = self.state, self.last_heartbeat, self.boot
            now = time.time()
            if state is State.BOOTING and last is None and boot is not None \
                    and now - boot.power_on > self.boot_timeout:
                self._set(State.NO_RESPONSE, f"no heartbeat within {self.boot_timeout} s")
            elif state not in SILENT and last is not None and now - last > self.lost_after * self.heartbeat_period:
                self._set(State.LOST, f"no heartbeat for {now - last:.3f} s")

    def _recent(self, count: int = 5) -> str:
        return ", ".join(f"{t.old.value}->{t.new.value} ({t.reason})" for t in self.history[-count:]) or "none"


def _key(msg) -> tuple:
    return type(msg), msg._channel, msg._signature_id
