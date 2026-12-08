"""RealHttpComAdapter against the local HttpCom service (no fake): run with  python -m pytest -q -s real_httpcom

Fill in real_httpcom/settings.py first. The tests use only the public API (Comm, comm.adapter) and the loopback
pairs of the settings; measurements are printed (-s) and belong in the report.
"""

__author__ = "İsmail Baysal"

import logging
import statistics
import threading
import time

import pytest

from asl_testing import AdapterError, Comm, Direction, LinkError, MessageSent, RxOverflow, Timing
from real_httpcom import settings
from real_httpcom.conftest import Probe, ProbeProject

PAIRS = settings.LOOPBACKS
PAIR_IDS = [f"{tx}->{rx}" for tx, rx in PAIRS]


def probe_tx(channel, seq: int, **kw) -> Probe:
    msg = Probe(channel=channel, direction=Direction.TX, **kw)
    msg.seq = seq
    for i in range(len(msg.data)):
        msg.data[i] = (seq + i) & 0xFF
    return msg


def collect(comm, event_type) -> list:
    events = []
    comm.subscribe(event_type, events.append)
    return events


def settle(seconds: float = 0.2) -> None:
    """Gives the subscriber threads time to take their events."""
    time.sleep(seconds)


# ---------------------------------------------------------------- send and receive

def test_send_returns_true_and_the_httpcom_time(comm):
    sent = collect(comm, MessageSent)
    tx_channel = PAIRS[0][0]
    assert comm.send(probe_tx(tx_channel, 1))
    assert comm.send(probe_tx(tx_channel, 2))
    settle()
    times = [ev.timestamp for ev in sent]
    print(f"\nHttpCom time of two sends (s): {times}")
    assert len(times) == 2 and all(t is not None and t > 0 for t in times)
    assert times[1] >= times[0]


@pytest.mark.parametrize("pair", PAIRS, ids=PAIR_IDS)
def test_loopback_delivers_the_same_bytes(comm, pair):
    tx_channel, rx_channel = pair
    rx = Probe(channel=rx_channel)
    rx.has_new()
    tx = probe_tx(tx_channel, 0x12345678)
    started = time.monotonic()
    assert comm.send(tx)
    assert comm.wait_new(rx, timeout=settings.WAIT) == 1, f"nothing came back on {rx_channel}"
    print(f"\n{tx_channel} -> {rx_channel}: answer seen after {1000 * (time.monotonic() - started):.1f} ms")
    assert bytes(rx) == bytes(tx)
    assert rx.rx_timestamp is not None


# ---------------------------------------------------------------- errors

def test_missing_interface_fails_with_adapter_error(comm):
    errors = collect(comm, LinkError)
    assert not comm.send(probe_tx(settings.MISSING, 1))
    with pytest.raises(AdapterError) as raised:
        comm.adapter.receive(settings.MISSING)
    settle()
    print(f"\nmissing interface: status={raised.value.status} code={raised.value.code} {raised.value}")
    assert errors and isinstance(errors[0].error, AdapterError)


def test_unreachable_httpcom_stops_open():
    adapter = settings.make_adapter(settings.RealChannels, wrapper=settings.make_unreachable_wrapper(), timeout=1.0)
    ProbeProject.clear_registry()
    comm = Comm(adapter, [ProbeProject])
    started = time.monotonic()
    with pytest.raises(AdapterError) as raised:
        comm.open()
    comm.close()
    print(f"\nunreachable HttpCom: open failed after {time.monotonic() - started:.2f} s: {raised.value!r}")
    assert raised.value.__cause__ is not None, "the original error must be kept (raise ... from error)"


# ---------------------------------------------------------------- open

def test_open_drops_packets_left_from_before(adapter, caplog):
    tx_channel, rx_channel = PAIRS[0]
    adapter.send(tx_channel, bytes(probe_tx(tx_channel, 7)))       # not opened yet: lands in the HttpCom buffer
    time.sleep(0.2)
    ProbeProject.clear_registry()
    comm = Comm(adapter, [ProbeProject])
    rx = Probe(channel=rx_channel)
    rx.has_new()
    with caplog.at_level(logging.INFO):
        comm.open()
    try:
        assert any("receive buffer cleared" in line and str(rx_channel) in line for line in caplog.messages)
        assert comm.wait_new(rx, timeout=0.5) == 0, "a packet from before open() was handled"
    finally:
        comm.close()


# ---------------------------------------------------------------- config and filter

def test_config_is_written_and_read_back(comm):
    if settings.CONFIG is None:
        pytest.skip("settings.CONFIG is None")
    channel, values = settings.CONFIG
    before = comm.adapter.get_config(channel)
    print(f"\nconfig of {channel}: {before}")
    try:
        comm.adapter.set_config(channel, **values)
        after = comm.adapter.get_config(channel)
        assert {k: after.get(k) for k in values} == values
    finally:
        comm.adapter.set_config(channel, **{k: before[k] for k in values if k in before})


def test_filter_passes_only_its_group(comm):
    tx_channel, rx_channel = PAIRS[0]
    kind, groups = comm.adapter.get_filter(rx_channel)
    print(f"\nfilter of {rx_channel} before the test: {kind} {groups}")
    rx = Probe(channel=rx_channel, history=16)
    try:
        comm.adapter.set_filter(rx_channel, [[(0, 0x5A)]])           # first byte (seq, little endian) == 0x5A
        assert comm.adapter.get_filter(rx_channel) == ("INCLUSIVE", [[(0, 0x5A)]])
        mark = rx.rx_history.mark()
        assert comm.send(probe_tx(tx_channel, 0x11))
        assert comm.send(probe_tx(tx_channel, 0x5A))
        assert comm.wait_for(rx, lambda m: m.seq == 0x5A, timeout=settings.WAIT, after=mark) is not None
        time.sleep(0.2)
        assert [r.snapshot().seq for r in rx.rx_history.since(mark)] == [0x5A]
        comm.adapter.clear_filter(rx_channel)
        assert comm.adapter.get_filter(rx_channel)[0] == "NONE"
    finally:
        if kind == "NONE":
            comm.adapter.clear_filter(rx_channel)
        else:
            comm.adapter.set_filter(rx_channel, groups, kind)


# ---------------------------------------------------------------- load and concurrency

@pytest.mark.parametrize("rate", settings.LOAD_RATES)
def test_periodic_loopback_loses_nothing(comm, rate):
    tx_channel, rx_channel = PAIRS[0]
    expected = int(rate * settings.LOAD_SECONDS)
    rx = Probe(channel=rx_channel, history=expected + 1000)
    overflows = collect(comm, RxOverflow)
    errors = collect(comm, LinkError)

    durations = []
    get = comm.adapter.get

    def timed_get(*args, **kw):
        started = time.perf_counter()
        try:
            return get(*args, **kw)
        finally:
            durations.append(time.perf_counter() - started)
    comm.adapter.get = timed_get                                     # measures every GET of the reading threads

    tx = probe_tx(tx_channel, 0, tx=Timing(1.0 / rate))
    tx.on_send(lambda m: setattr(m, "seq", m.seq + 1))
    mark = rx.rx_history.mark()
    comm.start(tx)
    time.sleep(settings.LOAD_SECONDS)
    comm.stop(tx)
    time.sleep(0.5)                                                  # the last packets come back
    sent = tx.tx_state.count
    seqs = [r.snapshot().seq for r in rx.rx_history.since(mark)]
    missing = sorted(set(range(1, sent + 1)) - set(seqs))
    settle()
    print(f"\n{rate} Hz for {settings.LOAD_SECONDS} s: sent {sent}, received {len(seqs)}, missing {len(missing)}"
          f"{' (first: ' + str(missing[:10]) + ')' if missing else ''}, overflow {len(overflows)}, "
          f"LinkError {len(errors)}")
    if durations:
        ms = sorted(1000 * d for d in durations)
        print(f"GET: {len(ms)} requests, mean {statistics.mean(ms):.2f} ms, "
              f"p95 {ms[int(0.95 * (len(ms) - 1))]:.2f} ms, max {ms[-1]:.2f} ms")
    assert sent >= 0.9 * expected, f"only {sent} of {expected} were sent"
    assert seqs == sorted(seqs), "packets came back out of order"
    assert not missing and not overflows and not errors


def test_pairs_work_at_the_same_time(comm):
    count = 50
    received = {}
    rxs = {pair: Probe(channel=pair[1], history=count + 10) for pair in PAIRS}
    marks = {pair: rx.rx_history.mark() for pair, rx in rxs.items()}
    errors = collect(comm, LinkError)

    def send_all(pair):
        for i in range(1, count + 1):
            comm.send(probe_tx(pair[0], i))
            time.sleep(0.002)

    threads = [threading.Thread(target=send_all, args=(pair,)) for pair in PAIRS]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    deadline = time.monotonic() + settings.WAIT
    while time.monotonic() < deadline:
        received = {pair: len(rxs[pair].rx_history.since(marks[pair])) for pair in PAIRS}
        if all(n == count for n in received.values()):
            break
        time.sleep(0.05)
    settle()
    print(f"\nat the same time, {count} each: {', '.join(f'{p[0]}->{p[1]}: {n}' for p, n in received.items())}")
    assert all(n == count for n in received.values())
    assert not errors
