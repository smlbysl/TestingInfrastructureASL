"""RealHttpComAdapter on a stand-in HttpClient: names of the wrapper's methods, protocol selection, answers, errors.

The stand-in keeps buffers per (protocol, interface) like HttpCom: the same interface number of Ethernet and
serial is a different buffer.
"""

__author__ = "İsmail Baysal"

import time
import unittest
from collections import defaultdict

from asl_testing import EthernetChannel, Rs422Channel
from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.httpcom.protocols import EthernetProtocol, Rs422Protocol
from asl_testing.adapter.httpcom.real import RealHttpComAdapter

ETH, SER = EthernetChannel(1), Rs422Channel(1)          # same number, different buffers
OK = {"status": "OK", "code": 200, "message": "OK"}


class StandInWrapper:
    """Has the methods of HttpClient; returns (status, header, json)."""

    def __init__(self):
        self.protocol = None
        self.calls: list[tuple] = []
        self.buffers = defaultdict(list)                    # (protocol, interface) -> HttpCom items
        self.configs = defaultdict(dict)
        self.filters = {}
        self.fail = None                                    # exception raised by the next call
        self.status = 200

    def _answer(self, name, *args, body=None):
        self.calls.append((name, self.protocol, *args))
        if self.fail is not None:
            raise self.fail
        if self.status != 200:
            return self.status, {}, {"statusInfo": {"status": "init mode", "code": self.status, "message": "init"}}
        return 200, {}, {"statusInfo": dict(OK), **(body or {})}

    def set_protocol_type(self, path):
        self.calls.append(("set_protocol_type", path))
        self.protocol = path

    def post(self, interfaceNo, RequestBody):
        return self._answer("post", interfaceNo, body={"timestamp": 5_000_000})

    def get_messages(self, interface):
        items, self.buffers[(self.protocol, interface)] = self.buffers[(self.protocol, interface)], []
        return self._answer("get_messages", interface, body={"messages": items, "isBufferOverflow": False})

    def delete_message(self, interfaceNo):
        self.buffers[(self.protocol, interfaceNo)] = []
        return self._answer("delete_message", interfaceNo, body={})

    def get_config(self, interfaceno):
        return self._answer("get_config", interfaceno, body=self.configs[(self.protocol, interfaceno)])

    def post_configure_post_message(self, interfaceNo, RequestBody):
        self.configs[(self.protocol, interfaceNo)].update(RequestBody)
        return self._answer("post_configure_post_message", interfaceNo)

    def get_filter(self, interfaceNo):
        return self._answer("get_filter", interfaceNo,
                            body=self.filters.get((self.protocol, interfaceNo), {"type": "NONE", "filter": []}))

    def post_configure_filter_message(self, interfaceNo, RequestBody):
        self.filters[(self.protocol, interfaceNo)] = RequestBody
        return self._answer("post_configure_filter_message", interfaceNo)


class RealAdapterTests(unittest.TestCase):
    def setUp(self):
        self.wrapper = StandInWrapper()
        self.adapter = RealHttpComAdapter(self.wrapper, channels=[ETH, SER], manual=True)

    def test_send_and_receive_on_the_protocol_of_the_channel(self):
        self.assertEqual(self.adapter.send(ETH, b"\x01\x02"), 5.0)            # timestamp in microseconds
        self.wrapper.buffers[("serials", 1)].append(Rs422Protocol(1e-6).simulate(SER, b"\x09", time.time()))
        self.assertEqual(self.adapter.receive(ETH).received, [])
        self.assertEqual([r.data for r in self.adapter.receive(SER).received], [b"\x09"])
        self.assertEqual([c for c in self.wrapper.calls if c[0] == "set_protocol_type"],
                         [("set_protocol_type", "ethernet"), ("set_protocol_type", "serials")])

    def test_protocol_is_set_only_when_it_changes(self):
        self.adapter.receive(ETH)
        self.adapter.receive(ETH)
        self.assertEqual(sum(1 for c in self.wrapper.calls if c[0] == "set_protocol_type"), 1)

    def test_open_deletes_the_buffers(self):
        self.wrapper.buffers[("ethernet", 1)].append(EthernetProtocol(1e-6).simulate(ETH, b"\x01", time.time()))
        self.adapter.open(None)
        self.addCleanup(self.adapter.close)
        self.assertIn(("delete_message", "ethernet", 1), self.wrapper.calls)
        self.assertIn(("delete_message", "serials", 1), self.wrapper.calls)
        self.assertEqual(self.adapter.receive(ETH).received, [])

    def test_error_answer_and_exception(self):
        self.wrapper.status = 503
        self.adapter.ready_timeout = 0.6                         # INIT (503): retried, then given up
        started = time.monotonic()
        with self.assertRaises(AdapterError) as ctx:
            self.adapter.open(None)
        self.assertEqual(ctx.exception.status, 503)
        self.assertIn("INIT mode", str(ctx.exception))
        self.assertGreaterEqual(time.monotonic() - started, 0.5)
        self.wrapper.status, self.wrapper.fail = 200, ConnectionError("refused")
        with self.assertRaises(AdapterError) as ctx:
            self.adapter.receive(ETH)
        self.assertIsInstance(ctx.exception.__cause__, ConnectionError)

    def test_config_and_filter(self):
        self.adapter.set_config(ETH, buffersize=2000)
        self.assertEqual(self.adapter.get_config(ETH), {"buffersize": 2000})
        self.assertEqual(self.adapter.get_config(SER), {})                      # another buffer, another config
        self.adapter.set_filter(ETH, [[(0, 0x5A), (1, 0x01)]])
        self.assertEqual(self.wrapper.filters[("ethernet", 1)],
                         {"type": "INCLUSIVE", "filter": [[{"filterBytePos": 0, "filterValue": 0x5A},
                                                           {"filterBytePos": 1, "filterValue": 0x01}]]})
        self.assertEqual(self.adapter.get_filter(ETH), ("INCLUSIVE", [[(0, 0x5A), (1, 0x01)]]))
        self.adapter.clear_filter(ETH)
        self.assertEqual(self.adapter.get_filter(ETH), ("NONE", []))


if __name__ == "__main__":
    unittest.main()
