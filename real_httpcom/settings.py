"""Settings of the local HttpCom for the real HttpCom tests: the only file to fill in.

Everything that depends on the local station is here: how the HttpClient is created, which HttpCom interfaces
the tests use, which of them are looped back, and the limits of the load test. The tests do not change.
"""

__author__ = "İsmail Baysal"

from asl_testing import ChannelSet, EthernetChannel, Rs422Channel


# ---------------------------------------------------------------- wrapper and adapter

def make_wrapper():
    """HttpClient instance connected to the local HttpCom (address from an environment variable, not in code)."""
    raise NotImplementedError("real_httpcom/settings.py: make_wrapper() is not filled in")


def make_unreachable_wrapper():
    """HttpClient instance pointing to an address or port where no HttpCom answers (connection error test)."""
    raise NotImplementedError("real_httpcom/settings.py: make_unreachable_wrapper() is not filled in")


def make_adapter(channels, wrapper=None, **reading):
    """RealHttpComAdapter on the given channels; reading: manual, poll_interval, timeout ..."""
    from asl_testing.adapter.httpcom.real import RealHttpComAdapter
    return RealHttpComAdapter(wrapper if wrapper is not None else make_wrapper(), channels=channels, **reading)


# ---------------------------------------------------------------- interfaces of the local HttpCom

class RealChannels(ChannelSet):
    """HttpCom interfaces the tests use; each must exist in the HttpCom INI. Change the numbers to the local setup."""
    SER_A = Rs422Channel(0)
    SER_B = Rs422Channel(1)
    ETH_A = EthernetChannel(0)
    ETH_B = EthernetChannel(1)


# (sent on, received on): a cable or a HttpCom loopback between the two interfaces. Remove a pair that has no loopback.
LOOPBACKS = [
    (RealChannels.SER_A, RealChannels.SER_B),
    (RealChannels.ETH_A, RealChannels.ETH_B),
]

MISSING = Rs422Channel(99)          # an interface that does not exist in HttpCom: requests must fail with AdapterError

# A setting that is safe to write during the test (it is restored afterwards); None: the config test is skipped.
CONFIG = (RealChannels.SER_A, {"baudRate": 115200})

# Load test on the first loopback pair: packets per second and duration.
LOAD_RATES = (200, 1000)
LOAD_SECONDS = 3.0

POLL_INTERVAL = 0.005               # read interval of the adapter (seconds)
WAIT = 2.0                          # how long a test waits for a looped back packet (seconds)
