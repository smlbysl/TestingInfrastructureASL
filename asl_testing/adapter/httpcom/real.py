"""RealHttpComAdapter: HttpComAdapter on the user's HttpClient (the module that makes the HTTP requests to HttpCom).

    from my_tools.http_client import HttpClient          # the user's module; this file does not import it
    httpcom = RealHttpComAdapter(HttpClient(...), channels=MyChannels)

The wrapper is given in the constructor (duck typing), so the library does not depend on the user's module;
only this file knows the names of its methods. Every method of the wrapper returns
(resStatusCode, resHeader, resJson); the protocol is chosen before a request with set_protocol_type(path).

    HttpComAdapter request                      HttpClient
    post(path, interface, body)             post(interfaceNo, RequestBody)
    get(path, interface)                    get_messages(interface)
    delete_messages(path, interface)        delete_message(interfaceNo)            200 "Messages deleted"
    read_config(path, interface)            get_config(interfaceNo)
    write_config(path, interface, ...)      post_configure_post_message(interfaceNo, RequestBody)
    read_filter(path, interface)            get_filter(interfaceNo)
    write_filter(path, interface, ...)      post_configure_filter_message(interfaceNo, RequestBody)

The protocol is a state of the wrapper, so set_protocol_type and the request are made under one lock: a
reading thread cannot switch the protocol under another one's request. The protocol is set again only when it
changes. There is one wrapper object on the station (station.client); with one protocol (today only
Ethernet) the lock only orders the requests.

The wrapper has no timeout: the timeout of the adapter is not applied, and a request that is never answered
holds its thread and, through the lock, every other request (real_httpcom/README.md, risks).
An exception of the wrapper (connection, timeout) becomes an AdapterError with the original as __cause__;
an answer other than 200 becomes an AdapterError through answer() (e.g. 404 no such interface, 503 init mode).
"""

__author__ = "İsmail Baysal"

import threading
from typing import Any, Callable, Optional

from asl_testing.adapter.base import AdapterError, FilterGroups
from asl_testing.adapter.httpcom.adapter import HttpComAdapter


class RealHttpComAdapter(HttpComAdapter):
    def __init__(self, wrapper, *, channels, configs=None, manual: bool = False, poll_interval: float = 0.005,
                 time_unit: float = 1e-6, timeout: Optional[float] = None, log=None, interfaces=None,
                 config_check: str = "apply", ready_timeout: float = 30.0):
        super().__init__(time_unit, timeout, log, channels=channels, configs=configs, manual=manual,
                         poll_interval=poll_interval, interfaces=interfaces, config_check=config_check,
                         ready_timeout=ready_timeout)
        self.wrapper = wrapper
        self._lock = threading.Lock()                   # set_protocol_type + request together
        self._protocol: Optional[str] = None            # protocol set in the wrapper

    # ---------------------------------------------------------------- message flow

    def post(self, path: str, interface: int, body: dict, timeout: float) -> dict:
        return self._request("POST", path, interface, lambda w: w.post(interface, body))

    def get(self, path: str, interface: int, timeout: float) -> dict:
        return self._request("GET", path, interface, lambda w: w.get_messages(interface))

    def delete_messages(self, path: str, interface: int, timeout: float) -> dict:
        return self._request("DELETE", path, interface, lambda w: w.delete_message(interface))

    # ---------------------------------------------------------------- config and filter

    def read_config(self, path: str, interface: int) -> dict:
        answer = self._request("GET config", path, interface, lambda w: w.get_config(interface))
        return {k: v for k, v in answer.items() if k != "statusInfo"}

    def write_config(self, path: str, interface: int, settings: dict) -> None:
        self._request("POST config", path, interface, lambda w: w.post_configure_post_message(interface, settings))

    def read_filter(self, path: str, interface: int) -> tuple[str, FilterGroups]:
        answer = self._request("GET filter", path, interface, lambda w: w.get_filter(interface))
        groups = [[(int(item["filterBytePos"]), int(item["filterValue"])) for item in group]
                  for group in answer.get("filter") or []]
        return answer.get("type", "NONE"), groups

    def write_filter(self, path: str, interface: int, kind: str, groups: FilterGroups) -> None:
        body = {"type": kind,
                "filter": [[{"filterBytePos": pos, "filterValue": value} for pos, value in group] for group in groups]}
        self._request("POST filter", path, interface, lambda w: w.post_configure_filter_message(interface, body))

    # ---------------------------------------------------------------- internals

    def _request(self, what: str, path: str, interface: int, call: Callable[[Any], tuple]) -> dict:
        """set_protocol_type(path) if it changed, then the call; (status, header, json) -> answer body."""
        try:
            with self._lock:
                if self._protocol != path:
                    self.wrapper.set_protocol_type(path)
                    self._protocol = path
                status, _header, body = call(self.wrapper)
        except Exception as error:
            raise AdapterError(f"HttpCom {what} {path}/{interface}: {error!r}") from error
        return self.answer(status, body)
