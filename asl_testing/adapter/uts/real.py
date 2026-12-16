"""RealUtsAdapter: the adapter of the real UTS. It makes its ApiWrapper itself (the user's module is imported here).

    uts = RealUtsAdapter({MyChannels.CONTROL: {"protocol": "rs422", "interface": 0}}, poll_interval=0.005)

    # stations/lab1.toml: via "httpcom" builds this adapter; [httpcom] holds only its settings
    "rs422.p0" = { via = "httpcom", protocol = "rs422", interface = 0 }

TO DO (the user / the local AI, docs/local-ai/uts_adapter.md):
    make_wrapper()      import the ApiWrapper and return a ready instance (address from the environment, not in code)
    post, get           the message flow through the wrapper (required)
    read_config, write_config, read_filter, write_filter    config and filters through the wrapper
Everything else (send, receive, reading threads, config / filter API, locks) is done by UtsAdapter and the base.
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.base import FilterGroups
from asl_testing.adapter.uts.adapter import UtsAdapter
from asl_testing.channel.channel import Channel


class RealUtsAdapter(UtsAdapter):
    def __init__(self, lines: dict[Channel, dict], **settings):
        """settings: manual, poll_interval, timeout, time_unit, log (the [httpcom] section of a station file)."""
        super().__init__(lines, **settings)
        self.wrapper = self.make_wrapper()

    def make_wrapper(self):
        """The ApiWrapper connected to the local UTS."""
        # TO DO: from <the user's module> import ApiWrapper
        #        return ApiWrapper(...)
        raise NotImplementedError("RealUtsAdapter.make_wrapper: import and build the ApiWrapper here "
                                  "(docs/local-ai/uts_adapter.md)")

    # ---------------------------------------------------------------- message flow (required)

    def post(self, path: str, interface: int, body: dict, timeout: float) -> dict:
        # TO DO: status, answer = self.wrapper.<post>(path, interface, body, timeout=timeout)
        #        (timeout / connection errors -> AdapterError ... from error); return self.answer(status, answer)
        raise NotImplementedError("RealUtsAdapter.post")

    def get(self, path: str, interface: int, timeout: float) -> dict:
        # TO DO: the same pattern with the wrapper's GET
        raise NotImplementedError("RealUtsAdapter.get")

    # ---------------------------------------------------------------- config and filters

    def read_config(self, path: str, interface: int) -> dict:
        raise NotImplementedError("RealUtsAdapter.read_config")

    def write_config(self, path: str, interface: int, settings: dict) -> None:
        raise NotImplementedError("RealUtsAdapter.write_config")

    def read_filter(self, path: str, interface: int) -> tuple[str, FilterGroups]:
        raise NotImplementedError("RealUtsAdapter.read_filter")

    def write_filter(self, path: str, interface: int, kind: str, groups: FilterGroups) -> None:
        raise NotImplementedError("RealUtsAdapter.write_filter")
