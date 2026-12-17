"""Node: built from [nodes] of the station, attached at open, its attributes go back at the end of a scope."""

__author__ = "İsmail Baysal"

import time
import unittest
from pathlib import Path

from asl_testing import Bench, Direction, LinkError, MessageSent, Node, Station, on
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut

ROOT = Path(__file__).resolve().parents[1]
SRC, DEST = 0x0001, 0x0002
EVENTS = []


class EchoNode(Node):
    mode = "echo"

    def messages(self):
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

    def on_open(self):
        self.opened = True

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)
    def reply(self, values):
        if self.mode == "echo":
            self.answer.comut[0] = values.comut[0]
            self.play(self.answer)

    @on(comut(DEST, SRC, 0x20))
    def seen(self, values):
        EVENTS.append(values.comut[0])

    @on(LinkError)
    def link(self, event):
        EVENTS.append("link")


def station(nodes) -> Station:
    st = Station.load(ROOT / "stations" / "sim.toml")
    st.nodes = nodes
    return st


class NodeTests(unittest.TestCase):
    def setUp(self):
        ProjectBase.clear_registry()
        EVENTS.clear()
        self.bench = Bench(station({"echo": "tests.test_node:EchoNode"}), MyChannels, [ProjectBase])
        self.bench.open()
        self.addCleanup(self.bench.close)

    def request(self, value):
        status = comut(DEST, SRC, 0x20)
        status.has_new()
        self.bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(value, 0)))
        return self.bench.comm.wait_new(status, timeout=0.5), status

    def test_node_answers_and_sees_its_packets(self):
        node = self.bench.node("echo")
        self.assertTrue(node.opened)
        count, status = self.request(9)
        self.assertEqual((count, status.comut[0]), (1, 9))
        time.sleep(0.05)
        self.assertEqual(EVENTS, [9])

    def test_attributes_go_back_at_the_end_of_the_test_and_the_suite(self):
        node = self.bench.node("echo")
        self.bench.begin_suite()
        node.mode = "quiet"
        self.bench.begin_test()
        node.mode = "echo"
        node.extra = 1
        self.assertEqual(self.request(3)[0], 1)
        self.bench.end_test()
        self.assertEqual(node.mode, "quiet")
        self.assertFalse(hasattr(node, "extra"))
        self.assertEqual(self.request(3)[0], 0)
        self.bench.end_suite()
        self.assertEqual(node.mode, "echo")
        self.assertNotIn("mode", vars(node))

    def test_subscriptions_stay_over_tests_and_go_at_close(self):
        before = len(self.bench.comm.bus.subscribers())
        self.bench.begin_test()
        self.bench.end_test()
        self.assertEqual(len(self.bench.comm.bus.subscribers()), before)
        self.bench.close()
        self.assertEqual(len(self.bench.comm.bus.subscribers()), 0)

    def test_missing_node_is_an_error(self):
        with self.assertRaisesRegex(LookupError, "node 'motor' is not in \\[nodes\\].*nodes: echo"):
            self.bench.node("motor")


class StationNodeTests(unittest.TestCase):
    def test_wrong_nodes_section(self):
        data = {"interfaces": {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0}}}
        with self.assertRaisesRegex(ValueError, "nodes"):
            Station.from_dict({**data, "nodes": {"a": 1}})
        with self.assertRaisesRegex(ValueError, "not found"):
            Station.from_dict({**data, "nodes": {"a": "nowhere:Node"}}).node_classes()

    def test_play_needs_a_simulated_adapter(self):
        class Plain:
            pass
        node = Node.__new__(Node)
        node.name = "n"
        node.bench = type("B", (), {"adapters": type("A", (), {"adapter_of": lambda self, ch: Plain()})()})()
        with self.assertRaisesRegex(TypeError, "inject"):
            node.play(comut(DEST, SRC, 0x20, direction=Direction.TX))


if __name__ == "__main__":
    unittest.main()
