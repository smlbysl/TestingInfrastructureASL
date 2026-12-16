"""Settings of the local UTS for the real UTS tests: the only file to fill in.

Everything that depends on the local station is here: how the ApiWrapper is created, which UTS interfaces
the tests use, which of them are looped back, and the limits of the load test. The tests do not change.
"""

__author__ = "İsmail Baysal"

from asl_testing import Channel, ChannelSet


# ---------------------------------------------------------------- wrapper and adapter

def make_wrapper():
    """ApiWrapper instance connected to the local UTS (address from an environment variable, not in code)."""
    raise NotImplementedError("real_uts/settings.py: make_wrapper() is not filled in")


def make_unreachable_wrapper():
    """ApiWrapper instance pointing to an address or port where no UTS answers (connection error test)."""
    raise NotImplementedError("real_uts/settings.py: make_unreachable_wrapper() is not filled in")


def make_adapter(channels, wrapper=None, **reading):
    """RealUtsAdapter on the lines of the given channels (LINES); reading: manual, poll_interval, timeout ..."""
    from asl_testing.adapter.uts.real import RealUtsAdapter
    channels = list(channels.all()) if isinstance(channels, type) else list(channels)
    lines = {channel: LINES[channel] for channel in channels + [MISSING]}
    return RealUtsAdapter(wrapper if wrapper is not None else make_wrapper(), lines, **reading)


def make_uts(lines, **settings):
    """What a station file names for via "httpcom" ([httpcom] class = "real_uts.settings:make_uts")."""
    from asl_testing.adapter.uts.real import RealUtsAdapter
    return RealUtsAdapter(make_wrapper(), lines, **settings)


# ---------------------------------------------------------------- interfaces of the local UTS

class RealChannels(ChannelSet):
    """Channels the tests use (names only); their UTS interfaces are in LINES."""
    SER_A = Channel("rs422.a")
    SER_B = Channel("rs422.b")
    ETH_A = Channel("ethernet.a")
    ETH_B = Channel("ethernet.b")


MISSING = Channel("rs422.missing")  # an interface that does not exist in UTS: requests must fail with AdapterError

# UTS line of every channel; each interface must exist in the UTS INI (but MISSING). Change the numbers to the
# local setup.
LINES = {
    RealChannels.SER_A: {"protocol": "rs422", "interface": 0},
    RealChannels.SER_B: {"protocol": "rs422", "interface": 1},
    RealChannels.ETH_A: {"protocol": "ethernet", "interface": 0},
    RealChannels.ETH_B: {"protocol": "ethernet", "interface": 1},
    MISSING: {"protocol": "rs422", "interface": 99},
}


# (sent on, received on): a cable or a UTS loopback between the two interfaces. Remove a pair that has no loopback.
LOOPBACKS = [
    (RealChannels.SER_A, RealChannels.SER_B),
    (RealChannels.ETH_A, RealChannels.ETH_B),
]

# A setting that is safe to write during the test (it is restored afterwards); None: the config test is skipped.
CONFIG = (RealChannels.SER_A, {"baudRate": 115200})

# Load test on the first loopback pair: packets per second and duration.
LOAD_RATES = (200, 1000)
LOAD_SECONDS = 3.0

POLL_INTERVAL = 0.005               # read interval of the adapter (seconds)
WAIT = 2.0                          # how long a test waits for a looped back packet (seconds)
