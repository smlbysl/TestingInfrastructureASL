"""Dut: the device under test. A node that only listens: it keeps the state of the device from its packets and
brings the device to the state a test needs.

    class MyDut(Dut):
        heartbeat = status_msg              # its packets show the device is alive
        lost_after = 0.5                    # no heartbeat for this long: "LOST"
        boot_timeout = 10.0                 # power on -> ready
        ready = "OPERATIONAL"               # what ensure() brings it to by default

        @on(status_msg)
        def read_status(self, values):      # the state from a packet: the project's names
            self.state = {0: "BOOTING", 1: "PBIT", 2: "OPERATIONAL", 7: "FAULT"}.get(values.mode, "UNKNOWN")

        def go_IBIT(self):                  # how to ask for a state: bench.dut.request("IBIT")
            self.send(ibit_cmd)

    # stations/<desk>.toml
    [dut]
    class = "projects.example_project.dut:MyDut"

In a test (bench.dut; None if the station has no [dut]):

    bench.dut.ensure()                          # to `ready` (or ensure("PBIT")); DutNotReady: the test is an ERROR
    bench.dut.state                             # now; None before the first packet
    bench.dut.wait_state("FAULT", timeout=2)    # True / False
    bench.dut.request("IBIT", timeout=3)        # go_IBIT(), then the device must reach IBIT (a check: verify)
    bench.dut.request("IBIT", timeout=2, reached=False)    # negative test: the device must not reach it
    bench.dut.history                           # [(host time, before, after), ...]; time_in("BOOTING")

States: the names are the project's. The DUT itself sets only "OFF" (no heartbeat since the bench opened, or
power_off()) and "LOST" (the heartbeat stopped). The state is never taken back at the end of a test.

ensure(state): there already: done. "OFF" (or nothing seen within lost_after): power on (bench.power.on(); no power
supply: only waits). A state of recover_from ("LOST", "FAULT"): restart() (default: power off and on; a project
may write its own, e.g. a reset command). Then waits up to boot_timeout; else DutNotReady with the last states.

State manager (optional, a class without them is not checked):

    transitions = {"OFF": {"BOOTING"}, "BOOTING": {"PBIT", "LOST"}, ...}   allowed: state -> the states after it
    max_time = {"BOOTING": 5.0}                                            seconds a state may last
    def on_enter_FAULT(self, before): ...       def on_exit_BOOTING(self, after): ...       hooks, optional

Only what the device does is checked (a request() is always sent): a transition not in the table is the rule
violation dut/transition, a state longer than its max_time dut/time (severity "fail": the test goes on and is
FAILED at its end). They are rules of bench.rules: allow("dut"), expect_violation("dut/transition", count=1),
suspended("dut/time") work as for the other rules. Not checked: the first state seen, a transition to "OFF" (the
power may go off any time) and transitions from a state that is not a key of the table.
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
from typing import Callable, Optional

from asl_testing.bench.node import Node
from asl_testing.events.types import DutStateChanged, DutStateTooLong, MessageReceived
from asl_testing.testing import log, verify
from asl_testing.testing.rules import Rule, ensure_received, same_message

OFF, LOST = "OFF", "LOST"


class DutNotReady(Exception):
    """The DUT did not reach the state a test needs (a precondition, not the tested behaviour: ERROR)."""


class Dut(Node):
    heartbeat = None                        # a message (object or class); None: no OFF / LOST from the DUT
    lost_after: float = 1.0
    boot_timeout: float = 10.0
    ready: str = "OPERATIONAL"
    recover_from: tuple = (LOST, "FAULT")
    transitions: Optional[dict] = None
    max_time: dict = {}

    def __init__(self, bench, name: str = "dut"):
        super().__init__(bench, name)
        self.history: list[tuple[float, Optional[str], str]] = []
        self._state: Optional[str] = None
        self._since = time.time()
        self._last_beat: Optional[float] = None
        self._opened = time.time()
        self._too_long = False
        self._cond = threading.Condition()

    # ---------------------------------------------------------------- the state

    @property
    def state(self) -> Optional[str]:
        return self._state

    @state.setter
    def state(self, new: str) -> None:
        with self._cond:
            before = self._state
            if new == before:
                return
            now = time.time()
            self._state, self._since, self._too_long = new, now, False
            self.history.append((now, before, new))
            self._cond.notify_all()
        log.info(f"DUT {before or '-'} -> {new}")
        hooks = ([(f"on_exit_{before}", new)] if before is not None else []) + [(f"on_enter_{new}", before)]
        for hook, arg in hooks:
            fn = getattr(self, hook, None)
            if fn is not None:
                try:
                    fn(arg)
                except Exception:
                    logging.getLogger(__name__).exception("DUT %s failed", hook)
        self.comm.bus.publish(DutStateChanged(before, new, now))

    def wait_state(self, state: str, timeout: Optional[float] = None) -> bool:
        """Waits until the DUT is in state (timeout: boot_timeout); True if it is."""
        timeout = self.boot_timeout if timeout is None else timeout
        with self._cond:
            return self._cond.wait_for(lambda: self._state == state, timeout)

    def time_in(self, state: str) -> float:
        """Seconds the DUT was in state since the bench opened (the current stay included)."""
        total, now = 0.0, time.time()
        entries = self.history + [(now, self._state, None)]
        for (t0, _, s), (t1, _, _) in zip(entries, entries[1:]):
            if s == state:
                total += t1 - t0
        return total

    # ---------------------------------------------------------------- bringing it to a state

    def ensure(self, state: Optional[str] = None, timeout: Optional[float] = None) -> None:
        """Brings the DUT to state (default: ready) from wherever it is; DutNotReady if it does not get there."""
        target = state or self.ready
        if self._state == target:
            return
        if self._state is None and self.heartbeat is not None:
            with self._cond:                                    # just opened: wait for its first state
                self._cond.wait_for(lambda: self._state is not None, self.lost_after * 2)
            if self._state == target:
                return
        if self._state in self.recover_from:
            log.info(f"DUT {self._state}: restart")
            self.restart()
        elif self._state in (None, OFF):
            self.power_on()
        if not self.wait_state(target, timeout):
            last = ", ".join(f"{b or '-'}->{a}" for _, b, a in self.history[-5:]) or "nothing seen"
            raise DutNotReady(f"DUT not {target} within {self.boot_timeout if timeout is None else timeout} s: "
                              f"state {self._state} ({last})")

    def request(self, state: str, timeout: Optional[float] = None, reached: bool = True) -> None:
        """Asks for a state with go_<state>(), then checks (verify) that the device reaches it within timeout
        (reached=False: that it does not)."""
        go: Optional[Callable] = getattr(self, f"go_{state}", None)
        if go is None:
            raise ValueError(f"{type(self).__name__} has no go_{state}(): how to ask for {state} is not written")
        go()
        timeout = self.boot_timeout if timeout is None else timeout
        ok = self.wait_state(state, timeout)        # reached=False: waits the whole time unless it gets there
        verify.verify_equal("reached" if ok else "not reached", "reached" if reached else "not reached",
                            f"dut {state}")

    def power_on(self) -> None:
        """Switches the power supply on (no [power]: nothing; the device is on by itself)."""
        if self.bench.power is not None:
            self.bench.power.on()

    def power_off(self) -> None:
        """Switches the power supply off; the state is OFF. RuntimeError without a [power]."""
        if self.bench.power is None:
            raise RuntimeError("power_off(): the station has no [power]")
        self.bench.power.off()
        self.state = OFF

    def restart(self) -> None:
        """Starts the device again (from recover_from): power off, off_time, on. A project may write its own."""
        if self.bench.power is None:
            log.warning("DUT restart: the station has no [power]; waiting only")
            return
        self.power_off()
        time.sleep(self.bench.power.off_time)
        self.power_on()

    # ---------------------------------------------------------------- the rules of the state manager

    def rules(self) -> list[Rule]:
        """The rules of transitions / max_time (the bench adds them); none if the class has neither."""
        found: list[Rule] = []
        if self.transitions is not None:
            found.append(DutTransition(self))
        if self.max_time:
            found.append(DutTime())
        return found

    # ---------------------------------------------------------------- called by the bench

    def attach(self) -> None:
        self._opened = time.time()
        super().attach()
        if self.heartbeat is not None:
            beat = self.heartbeat
            ensure_received(beat)

            def alive(event):
                if same_message(getattr(event, "message", None), beat):
                    self._last_beat = time.time()
            self._subscriptions.append(self.comm.bus.subscribe(MessageReceived, alive, name=f"{self.name}.heartbeat"))
        if self.heartbeat is not None or self.max_time:
            self.every(min(0.05, self.lost_after / 4), self._watch)

    def _watch(self) -> None:
        now = time.time()
        if self.heartbeat is not None:
            last, state = self._last_beat, self._state
            if state is None and last is None and now - self._opened > self.lost_after:
                self.state = OFF                                # nothing since the bench opened
            elif state not in (None, OFF, LOST) and now - max(last or 0.0, self._since) > self.lost_after:
                self.state = LOST                               # beats stopped (counted from entering the state)
        limit = self.max_time.get(self._state) if self._state is not None else None
        if limit is not None and not self._too_long and now - self._since > limit:
            self._too_long = True
            self.comm.bus.publish(DutStateTooLong(self._state, now - self._since, limit, now))


class DutTransition(Rule):
    group = "dut"
    events = (DutStateChanged,)

    def __init__(self, dut: Dut, **kw):
        super().__init__(name="transition", **kw)
        self.dut = dut

    def on_event(self, event):
        table = self.dut.transitions or {}
        if event.before is None or event.after == OFF or event.before not in table:
            return None
        if event.after not in table[event.before]:
            return f"{event.before} -> {event.after}"
        return None


class DutTime(Rule):
    group = "dut"
    events = (DutStateTooLong,)

    def __init__(self, **kw):
        super().__init__(name="time", **kw)

    def on_event(self, event):
        return f"{event.state} {event.seconds:.2f} s > {event.limit} s"
