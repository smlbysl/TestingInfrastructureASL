"""DUT, nodes and rules that name a signal ("status", "status.mode"): written once, the same with one message or two."""

__author__ = "İsmail Baysal"

import time
import unittest
from ctypes import c_int16, c_uint8, c_uint16, c_uint32

from asl_testing import (BaseMessageStructure, Bench, Channel, ChannelSet, Convert, Counter, Direction, Dut, InList,
                         MessageSent, Node, NotReceived, Periodic, Range, ReceivedWithin, RxGroup, Signals, Signature,
                         Station, TxGroup, Variant, on)
from asl_testing.testing.conditions import ConditionFailed, EventDef, run_event


class Ch(ChannelSet):
    ONE = Channel("one")


class Head(BaseMessageStructure, endian="little"):
    _fields_ = [("messageId", c_uint32)]
    _signature = Signature("messageId")
    _channel = Ch.ONE


class whole(Head):
    _fields_ = [("mode", c_uint8), ("temp", c_uint16), ("serial", c_uint32)]


class half_1(Head):
    _fields_ = [("op_state", c_uint8)]


class half_2(Head):
    _fields_ = [("temp_raw", c_int16), ("fault", c_uint8)]


class order(Head):
    _fields_ = [("mode_req", c_uint8)]
    _direction = Direction.TX


class Status(RxGroup):
    mode: int
    temp: float
    serial: int


class Fault(RxGroup):
    fault: int


class Command(TxGroup):
    mode_req: int


class Common(Signals):
    status: Status
    fault: Fault
    command: Command


class One(Common):
    def build(self):
        self.status = Status(whole(messageId=1))
        self.fault = None
        self.command = Command(order(messageId=9))


class Two(Common):
    def build(self):
        second = half_2(messageId=2)
        self.status = Status(half_1(messageId=1), second, missing=["serial"], names={
            "mode": "op_state", "temp": Convert("temp_raw", read=lambda v: v / 10, write=lambda v: round(v * 10))})
        self.fault = Fault(second)
        self.command = Command(order(messageId=9))


class Watcher(Node):
    def on_open(self):
        self._calls, self._modes, self._serials, self._orders = [], [], [], []

    @on("status")
    def whole_status(self, values):
        self._calls.append((values.mode, values.temp))

    @on("status.mode")
    def only_mode(self, values):
        self._modes.append(values.mode)

    @on("status.serial")
    def only_serial(self, values):
        self._serials.append(values.serial)

    @on("command", MessageSent)
    def order(self, values):
        self._orders.append(values.mode_req)


class MyDut(Dut):
    heartbeat = "status"
    lost_after = 0.1

    @on("status.mode")
    def read(self, values):
        self.state = {1: "PBIT", 2: "OPERATIONAL"}.get(values.mode, "UNKNOWN")


NAME = __name__


class Case(unittest.TestCase):
    def open(self, signals, dut=None, node=True, rules=(), variant=True):
        Head.clear_registry()
        data = {"interfaces": {"one": {"via": "sim", "protocol": "rs422", "interface": 1}}, "sim": {"poll_interval": 0.002}}
        if node:
            data["nodes"] = {"watcher": f"{NAME}:Watcher"}
        if variant:
            data["variant"] = "X"
        bench = Bench(Station.from_dict(data), Ch, [Head], rules=rules,
                      variants={"X": Variant(signals=signals, dut=dut)} if variant else None)
        bench.open()
        self.addCleanup(bench.close)
        return bench

    def until(self, what):
        end = time.monotonic() + 1
        while not what() and time.monotonic() < end:
            time.sleep(0.002)
        self.assertTrue(what())


class HandlerTests(Case):
    def test_the_same_calls_on_both(self):
        for signals in (One, Two):
            with self.subTest(signals.__name__):
                bench = self.open(signals)
                node = bench.node("watcher")
                for mode in (1, 1, 2):
                    bench.signals.status.play(mode=mode, temp=20 + mode, serial=5)
                bench.signals.command.send(mode_req=3)
                self.until(lambda: len(node._calls) == 3 and len(node._modes) == 3 and node._orders)
                time.sleep(0.02)
                self.assertEqual((node._calls, node._modes, node._orders), ([(1, 21), (1, 21), (2, 22)], [1, 1, 2], [3]))
                self.assertEqual(node._serials, [5, 5, 5] if signals is One else [])

    def test_a_value_does_not_wait_for_the_other_messages(self):
        bench = self.open(Two)
        node = bench.node("watcher")
        packet = bench.signals.status.messages[0].snapshot()
        packet.op_state = 2
        bench.adapters.adapter_of(Ch.ONE).inject(Ch.ONE, bytes(packet))
        self.until(lambda: node._modes == [2])
        self.assertEqual(node._calls, [])

    def test_mistakes(self):
        class Typo(Dut):
            @on("statuss")
            def read(self, values): ...

        class NoBeat(Dut):
            heartbeat = "fault"

        with self.assertRaisesRegex(ValueError, "no 'statuss'"):
            self.open(One, dut=Typo)
        with self.assertRaisesRegex(ValueError, "heartbeat = 'fault'.*does not have"):
            self.open(One, dut=NoBeat)
        with self.assertRaisesRegex(ValueError, "the bench has no signals"):
            self.open(None, variant=False)


class PlayTests(Case):
    def test_two_groups_in_one_message_keep_their_values(self):
        bench = self.open(Two)
        s = bench.signals
        s.status.play(mode=1, temp=30)
        s.fault.play(fault=7)
        self.until(lambda: s.fault.fault == 7)
        self.assertEqual((s.status.temp, s.status.mode), (30, 1))

    def test_a_missing_name_is_left_out_and_a_wrong_one_is_an_error(self):
        bench = self.open(Two)
        bench.signals.status.play(mode=1, serial=5)
        with self.assertRaisesRegex(AttributeError, "no 'serail'"):
            bench.signals.status.play(serail=5)

    def test_played_values_go_back_at_the_test_end(self):
        bench = self.open(One)
        status = bench.signals.status
        status.play(mode=2)
        with bench.test():
            status.play(temp=50)
            self.assertIsNotNone(status.wait(temp=50, after=0))         # arrived: not after the mark below
        mark = bench.mark()
        status.play()
        self.assertEqual(status.wait(mode=2, after=mark).snapshot().temp, 0)


class DutTests(Case):
    def test_the_states_and_the_heartbeat(self):
        for signals in (One, Two):
            with self.subTest(signals.__name__):
                bench = self.open(signals, dut=MyDut)
                bench.signals.status.play(mode=1)
                self.assertTrue(bench.dut.wait_state("PBIT", 1))
                bench.signals.status.play(mode=2)
                self.assertTrue(bench.dut.wait_state("OPERATIONAL", 1))
                self.assertTrue(bench.dut.wait_state("LOST", 1))

    def test_lost_when_one_message_of_the_heartbeat_stops(self):
        bench = self.open(Two, dut=MyDut)
        bench.signals.status.play(mode=2)
        self.assertTrue(bench.dut.wait_state("OPERATIONAL", 1))
        end = time.monotonic() + 1
        while bench.dut.state != "LOST" and time.monotonic() < end:
            bench.signals.fault.play(fault=0)                       # only the second message goes on
            time.sleep(0.02)
        self.assertEqual(bench.dut.state, "LOST")


class RuleTests(Case):
    def fails(self, bench, rule, plays, pause=0.0):
        """The text of the failure of a test with this rule; "" if it passes."""
        try:
            with bench.test():
                bench.rules.add(rule)
                for values in plays:
                    bench.signals.status.play(**values)
                    time.sleep(pause)
                time.sleep(0.02)
        except AssertionError as error:
            return str(error)
        return ""

    def test_the_same_result_on_both(self):
        cases = [(lambda: Range("status", "mode", 0, 3), [{"mode": 3}], [{"mode": 4}], "status.mode = 4"),
                 (lambda: InList("status", "temp", [20, 30]), [{"temp": 20}], [{"temp": 25}], "status.temp = 25"),
                 (lambda: Counter("status", "mode"), [{"mode": 1}, {"mode": 2}], [{"mode": 1}, {"mode": 3}], "expected 2"),
                 (lambda: Periodic("status", 0.5), [{}, {}], None, ""),
                 (lambda: Periodic("status", 0.005), None, [{}], "status: "),
                 (lambda: NotReceived("status"), [], [{}], "status received"),
                 (lambda: ReceivedWithin("status", 0.5), [{}], [], "not received")]
        for signals in (One, Two):
            bench = self.open(signals, node=False)
            for make, good, bad, text in cases:
                with self.subTest(signals.__name__, rule=repr(make())):
                    if good is not None:
                        self.assertEqual(self.fails(bench, make(), good), "")
                    if bad is not None:
                        self.assertIn(text, self.fails(bench, make(), bad, pause=0.01) or "passed")

    def test_one_violation_per_arrival(self):
        for signals in (One, Two):
            bench = self.open(signals, node=False)
            with bench.test():
                bench.rules.add(Range("status", "mode", 0, 3))
                bench.rules.expect_violation("range", count=2)
                for mode in (4, 1, 5):
                    bench.signals.status.play(mode=mode)
                time.sleep(0.02)

    def test_rules_of_the_bench_are_bound_when_it_opens(self):
        bench = self.open(Two, node=False, rules=[Range("status", "mode", 0, 3)])
        with self.assertRaisesRegex(AssertionError, "status.mode = 4"):
            with bench.test():
                bench.signals.status.play(mode=4)
                time.sleep(0.02)

    def test_a_signal_of_other_variants_is_not_checked(self):
        bench = self.open(Two, node=False, rules=[Range("status", "serial", 1, 9), ReceivedWithin("status.serial", 0.01)])
        with bench.test():
            bench.signals.status.play(mode=1)
        self.assertEqual([r.absent for r in bench.rules.all if r.name in ("range", "receivedwithin")], [True, True])

    def test_mistakes(self):
        for rule, text in ((Range("status", "mod", 0, 1), "no 'mod'"), (Periodic("statu", 1), "no 'statu'")):
            with self.assertRaisesRegex(ValueError, text):
                self.open(One, node=False, rules=[rule])
        with self.assertRaisesRegex(ValueError, "apart: 'status', 'mode'"):
            Range("status.mode", "mode", 0, 1)
        with self.assertRaisesRegex(ValueError, "the bench has no signals"):
            self.open(None, node=False, variant=False, rules=[Range("status", "mode", 0, 1)])


class RecordTests(Case):
    """rec.history(signals.status) of an @after_event record."""

    def record(self, bench, messages=None):
        status = bench.signals.status

        def start(b):
            for mode in (0, 0, 1, 2):
                status.play(mode=mode, temp=20 + mode, serial=5)
        status.play(mode=1, temp=50, serial=5)                      # before the event: not in the record
        self.until(lambda: status.history.first(mode=1, temp=50))
        rec = run_event(bench, EventDef("start", start, None, lambda b: status.history.first(mode=2), 1.0, 0.02,
                                        messages))
        status.play(mode=7, temp=90, serial=5)                      # after it: not in the record either
        self.until(lambda: status.mode == 7)
        return rec

    def test_the_same_answers_on_both(self):
        for signals in (One, Two):
            with self.subTest(signals.__name__):
                bench = self.open(signals)
                rec = self.record(bench)
                history = rec.history(bench.signals.status)
                first = history.first(mode=1)
                self.assertTrue(rec.start < first.seq <= rec.end)
                self.assertEqual(history.changes("mode"), [0, 1, 2])
                self.assertEqual(history.changes("mode", after=first.seq), [2])
                self.assertEqual(len(history.where(mode=0)), 2)
                self.assertEqual(history.first(lambda s: s.mode == 2 and s.temp == 22).snapshot().temp, 22)
                self.assertIsNone(history.first(mode=7))
                self.assertIsNone(history.first(temp=50))
                with self.assertRaisesRegex(AttributeError, "no 'mod'"):
                    history.first(mod=1)

    def test_messages_by_signal_name(self):
        for signals in (One, Two):                                  # One has no fault: left out
            with self.subTest(signals.__name__):
                bench = self.open(signals)
                rec = self.record(bench, ["status", "fault"])
                self.assertEqual(rec.history(bench.signals.status).changes("mode"), [0, 1, 2])
        rec = self.record(bench, [bench.signals.status.messages[0]])
        with self.assertRaisesRegex(LookupError, "did not record half_2 of Status"):
            rec.history(bench.signals.status)
        with self.assertRaisesRegex(ConditionFailed, "no 'stat'"):
            self.record(bench, ["stat"])

    def test_a_sent_group_is_an_error(self):
        bench = self.open(One)
        rec = self.record(bench)
        with self.assertRaisesRegex(TypeError, "is sent, not received"):
            rec.history(bench.signals.command)
        with self.assertRaisesRegex(TypeError, "takes a message"):
            rec.sent(bench.signals.command)


if __name__ == "__main__":
    unittest.main()
