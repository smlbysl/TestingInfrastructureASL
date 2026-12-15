"""Ready preconditions (fn(bench)) for @precondition: they make the state a test needs and leave it so.

    @precondition(power_on)                              # on if it is off; never switched off after the test
    @precondition(dut_state(State.OPERATIONAL))          # the DUT in this state (from wherever it is)
    @precondition(power_on, scope="suite")               # once for the test group

Power and the DUT state are never taken back at the end of a test or a suite: the next test makes the state it
needs with its own precondition, so the power is not switched off and on between tests.
"""

__author__ = "İsmail Baysal"

from typing import Callable, Optional

from asl_testing.testing import trace


def power_on(bench) -> None:
    """The DUT is powered: a DUT that is OFF is powered on (bench.dut.power_on), else the bench's power is
    switched on if it is not known to be on. Nothing is switched off."""
    dut = bench.dut
    if dut is not None:
        from asl_testing.bench.dut import State
        if dut.state is State.OFF:
            dut.power_on()
        else:
            trace.note(f"power already on (DUT {dut.state.value})")
        return
    if bench.power is None:
        raise RuntimeError(f"bench {bench.name or type(bench).__name__} has no power")
    if not bench.power.ensure_on():
        trace.note("power already on")


def dut_state(state, timeout: Optional[float] = None) -> Callable:
    """A precondition: the DUT in state (bench.dut.ensure: power on, power cycle or wait as needed)."""
    def fn(bench) -> None:
        if bench.dut is None:
            raise RuntimeError(f"bench {bench.name or type(bench).__name__} has no DUT")
        bench.dut.ensure(state, timeout)
    fn.__name__ = f"dut_{getattr(state, 'value', state)}".lower()
    return fn
