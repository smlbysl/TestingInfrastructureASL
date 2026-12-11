"""Signals: model over the messages of every variant (asl_testing/signals/). The example project
(examples/signals_project) runs the whole thing on two variants; here the parts one by one."""

__author__ = "İsmail Baysal"

import time
import unittest
from ctypes import c_uint8, c_uint16

from asl_testing import (BaseMessageStructure, Bench, Channel, ChannelSet, Direction, FakeHttpComAdapter, From,
                         Group, Interface, Key, Last, NotInVariant, Signature, SignalsError, To, Variant, Window,
                         check_signals, marks, variant)


class Lines(ChannelSet):
    A = Channel("ethernet.p8")


class Base(BaseMessageStructure, endian="big"):
    _fields_ = [("msgId", c_uint8)]
    _signature = Signature("msgId")
    _channel = Lines.A
    _id = 0

    def __init__(self, **kw):
        self.msgId = self._id
        super().__init__(**kw)


class Body(Group, endian="big"):
    pass


class Pair(Body):
    _fields_ = [("x", c_uint16), ("y", c_uint16)]


class Model(Body):
    _fields_ = [("mode", c_uint8), ("pos", Pair), ("vals", c_uint16 * 4), ("extra", c_uint8)]


class Cmd(Body):
    _fields_ = [("a", c_uint8), ("b", c_uint16)]


class whole(Base):
    _id = 1
    _fields_ = [("body", Model)]


class part1(Base):
    _id = 2
    _fields_ = [("cycle", c_uint8), ("mode", c_uint8), ("pos", Pair), ("v_lo", c_uint16 * 2)]


class part2(Base):
    _id = 3
    _fields_ = [("cycle", c_uint8), ("v_hi", c_uint16 * 2)]


class cmd1(Base):
    _id = 4
    _direction = Direction.TX
    _fields_ = [("cycle", c_uint8), ("a", c_uint8)]


class cmd2(Base):
    _id = 5
    _direction = Direction.TX
    _fields_ = [("cycle", c_uint8), ("b", c_uint16)]


def split(sync="latest", **kw):
    return From(part1, part2, rename={"v_lo": "vals[0:2]", "v_hi": "vals[2:4]"}, absent=["extra"], sync=sync,
                ignore=["cycle"], **kw)


def interface(sync="latest", **kw):
    return Interface(inputs={"status": Model}, outputs={"command": Cmd},
                     variants=[Variant("A", status=From(whole, at="body"), command=To(cmd1, cmd2, key="cycle")),
                               Variant("B", status=split(sync, **kw), command=To(cmd1, cmd2, key="cycle",
                                                                                  last=cmd1, send="all"))])


class MappingTests(unittest.TestCase):
    def test_check_and_plans(self):
        iface = interface()
        self.assertEqual(check_signals(iface), {"A": ["command", "status"], "B": ["command", "status"]})
        self.assertEqual(iface.plans("A")["status"].parts[0].copies, [(1, 0, 14)])     # one copy
        plan = iface.plans("B")["status"]
        self.assertEqual(plan.parts_of("vals"), [0, 1])
        self.assertEqual(plan.parts_of("extra"), [])

    def test_every_problem_in_one_error(self):
        bad = Interface(inputs={"status": Model}, variants=[Variant("X", status=From(
            part1, part2, rename={"nope": "mode"}))])
        with self.assertRaises(SignalsError) as ctx:
            check_signals(bad)
        text = str(ctx.exception)
        for words in ("v_lo", "v_hi", "rename 'nope'", "no message gives", "extra"):
            self.assertIn(words, text)

    def test_mapped_twice(self):
        bad = Interface(inputs={"status": Model}, variants=[Variant("X", status=From(
            part1, part2, rename={"v_lo": "vals[0:2]", "v_hi": "vals[0:2]"}, absent=["extra"], ignore=["cycle"]))])
        text = self._error(bad)
        self.assertIn("given twice: vals[0], vals[1]", text)
        self.assertIn("no message gives: vals[2], vals[3]", text)

    def _error(self, iface) -> str:
        try:
            check_signals(iface)
        except SignalsError as error:
            return str(error)
        return ""

    def test_convert_makes_a_value_copy(self):
        iface = Interface(inputs={"status": Model}, variants=[Variant("X", status=split(
            convert={"pos.x": (lambda r: r // 2, lambda v: v * 2)}))])
        part = iface.plans("X")["status"].parts[0]
        self.assertEqual(len(part.values), 1)


class Probe(Bench):
    projects = [Base]
    signals = None

    def create_adapters(self):
        return {"httpcom": FakeHttpComAdapter(channels=Lines)}


class BenchTests(unittest.TestCase):
    def open(self, variant_name, **kw):
        Base.clear_registry()
        bench = type("B", (Probe,), {"signals": interface(**kw), "variant": variant_name})()
        bench.open()
        self.addCleanup(bench.close)
        bench.reset()
        return bench

    def device(self, bench, group="status"):
        return bench.signals.encoder(group)

    def send(self, bench, model, key=None, only=None):
        for msg in self.device(bench).encode(model, key=key):
            if only is None or type(msg) in only:
                bench.adapter.inject(msg.channel, msg.pack())

    def test_variant_a_one_message(self):
        bench = self.open("A")
        m = Model(mode=2)
        m.pos.x, m.vals[3], m.extra = 7, 9, 1
        self.send(bench, m)
        rec = bench.signals.status.wait(mode=2, timeout=1.0)
        self.assertEqual((rec.value.pos.x, rec.value.vals[3], rec.value.extra), (7, 9, 1))
        self.assertEqual(rec.source("pos"), "whole")

    def test_variant_b_latest_and_absent(self):
        bench = self.open("B")
        m = Model(mode=1)
        m.vals[0], m.vals[3] = 5, 6
        self.send(bench, m, key=1)
        rec = bench.signals.status.wait(lambda s: s.vals[3] == 6, timeout=1.0)
        self.assertEqual((rec.value.mode, list(rec.value.vals)), (1, [5, 0, 0, 6]))
        self.assertTrue(rec.complete)
        with self.assertRaises(NotInVariant):
            rec.value.extra
        self.assertEqual(rec.source("vals"), ("part1", "part2"))

    def test_key_sync_and_incomplete(self):
        bench = self.open("B", sync=Key("cycle"))
        m = Model(mode=1)
        self.send(bench, m, key=1, only=(part1,))              # part2 of cycle 1 never comes
        m.mode = 2
        self.send(bench, m, key=2)
        rec = bench.signals.status.wait(mode=2, timeout=1.0)
        self.assertTrue(rec.complete)
        records = bench.signals.status.history.since(0)
        self.assertEqual([r.complete for r in records], [False, True])

    def test_window_and_last_sync(self):
        for sync in (Window(0.5), Last(part2)):
            with self.subTest(sync):
                bench = self.open("B", sync=sync)
                m = Model(mode=3)
                self.send(bench, m, key=1, only=(part1,))
                time.sleep(0.05)
                self.assertIsNone(bench.signals.status.value)       # half a group: no record
                self.assertEqual(bench.signals.status.partial.mode, 3)
                self.send(bench, m, key=1, only=(part2,))
                self.assertTrue(bench.signals.status.wait(mode=3, timeout=1.0).complete)
                bench.close()

    def test_history_questions(self):
        bench = self.open("A")
        for mode in (0, 1, 1, 2):
            self.send(bench, Model(mode=mode))
            bench.signals.status.wait(mode=mode, timeout=1.0)
        hist = bench.signals.status.history
        self.assertEqual([c[1:] for c in hist.changes("mode")], [(None, 0), (0, 1), (1, 2)])
        self.assertEqual(hist.first(mode=1).seq, hist.where(mode=1)[0].seq)
        self.assertTrue(bench.signals.status.wait(mode=1, since="test", timeout=0.1))
        self.assertIsNone(bench.signals.status.wait(mode=1, timeout=0.1))     # "now": not again

    def test_output_parts_key_and_test_window(self):
        bench = self.open("B")
        out = bench.signals.command
        bench.begin_test()
        self.assertTrue(out.set(a=3, b=500))
        sent = [p for p in bench.adapter.posted]
        self.assertEqual(len(sent), 2)                              # send="all", cmd1 (trigger) last
        c1, c2 = out.message(cmd1), out.message(cmd2)
        self.assertEqual((c1.a, c2.b, c1.cycle, c2.cycle), (3, 500, 1, 1))
        dec = bench.signals.decoder("command")
        self.assertIsNone(dec.feed(c2))
        self.assertEqual(dec.feed(c1).b, 500)                       # the trigger part completes it
        bench.end_test()
        self.assertEqual((out.value.a, c1.a, c2.b), (0, 0, 0))     # back to the start of the test

    def test_outputs_of_a_suite_block_stay_until_the_suite_ends(self):
        bench = self.open("B")
        out = bench.signals.command
        c1 = out.message(cmd1)
        bench.reset(suite="A")
        with bench.for_suite():
            out.set(a=4)
        bench.end_test()
        bench.reset(suite="A")
        self.assertEqual((out.value.a, c1.a), (4, 4))               # kept for the suite (also by reset)
        bench.reset(suite="B")
        self.assertEqual((out.value.a, c1.a), (0, 0))               # another suite: back

    def test_group_of_no_variant_and_choice(self):
        Base.clear_registry()
        with self.assertRaises(Exception) as ctx:
            type("B2", (Probe,), {"signals": interface(), "variant": ""})().open()
        self.assertIn("variant", str(ctx.exception))
        with self.assertRaises(SignalsError):
            type("B3", (Probe,), {"signals": interface(), "variant": "Z"})().open()


class VariantMarkTests(unittest.TestCase):
    def test_skip_on_another_variant(self):
        @variant("B")
        def test_x():
            pass

        bench = type("Fake", (), {"variant": "A"})()
        with self.assertRaises(unittest.SkipTest):
            marks.skip_variant(bench, test_x)
        bench.variant = "B"
        marks.skip_variant(bench, test_x)


if __name__ == "__main__":
    unittest.main()
