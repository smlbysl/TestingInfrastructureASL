"""Kullanım örnekleri (unittest). pytest dosyasıyla aynı arayüzler; CommTestCase yardımcılarıyla.

    python -m unittest examples.usage.test_usage_unittest -v
    pytest examples/usage/test_usage_unittest.py            # pytest de aynı sınıfları koşar

CommTestCase (tests/base.py) her testte: bench.reset() (temiz başlangıç), self.comm, self.adapter, self.bench,
self.rules, self.dut, self.power, self.manual, self.node(ad). Dekoratörler pytest ile aynı:
@use_rules, @allow, @precondition (asl_testing). Bölüm 6 kendi bench'ini açar (iki adaptör).
"""

import time
import unittest

from asl_testing import (THIS_CASE, case_mark, Direction, Level, Logic, MessageSent, Technique, Timing, allow, check, measure,
                         precondition, require, rule, spec, step, use_rules, verify)
from asl_testing.bench import use_bench
from asl_testing.bench.dut import State
from asl_testing.testing.rules import Counter, Periodic, Range
from examples.usage.helpers import CMD_ID, DEVICE, EXTRA_ID, HOST, MOTOR, STATUS_ID, MixedBench, UdpDevice
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka, comut, dut_cmd, dut_status, motor_cmd, request
from tests.base import CommTestCase

use_bench("demo", ["benches.sim", "benches.demo"], default=True)   # --station / ASL_STATION verilmediyse demo


# ====================================================================== 1 Mesaj arayüzü ve Comm

class MessageAndCommExamples(CommTestCase):
    def setUp(self):
        super().setUp()                                             # reset önce: mesajlar ondan sonra kurulur
        self.status = comut(DEVICE, HOST, STATUS_ID, history=100)
        self.tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)

    def device(self, value):
        self.tx.comut[0] = value
        self.device_sends(self.tx)                                  # simülasyon: cihaz gönderdi

    def test_expect_new(self):
        self.status.has_new()
        self.device(1)
        self.expect_new(self.status)                                # gelmezse FAIL, sebebi mesajda
        self.assertEqual(self.status.comut[0], 1)

    def test_expect_value_with_mark(self):
        mark = self.mark(self.status)                               # bundan sonrasına bak
        self.device(5)
        values = self.expect_value(self.status, lambda s: s.comut[0] == 5, after=mark, show=lambda s: s.comut[0])
        self.assertEqual(values.comut[0], 5)

    def test_wait_value_does_not_fail(self):
        values = self.wait_value(self.status, lambda s: s.comut[0] == 99, timeout=0.1)
        self.assertIsNone(values)                                   # wait_*: None / 0 döner, test düşmez

    def test_history_helpers(self):
        mark = self.mark(self.status)                               # geçmiş koşu boyunca kalır: buradan sonrası
        for v in (1, 2, 3):
            self.device(v)
        self.expect_value(self.status, lambda s: s.comut[0] == 3, after=mark)
        self.assertEqual(self.values(self.status, lambda s: s.comut[0]), [1, 2, 3])   # bu testin değerleri
        self.assertGreaterEqual(len(self.values(self.status, lambda s: s.comut[0], after=0)), 3)   # bütün koşu
        self.assertEqual(self.find_value(self.status, lambda s: s.comut[0] > 1).comut[0], 2)
        self.expect_in_history(self.status, lambda s: s.comut[0] == 1)

    def test_expect_silence(self):
        self.expect_silence(self.status, duration=0.1)              # 0.1 s hiç paket gelmez

    def test_send_and_start(self):
        req = request(HOST, DEVICE, 0x10, direction=Direction.TX)
        self.send(req)                                              # gönderilemezse FAIL
        cmd = motor_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX, tx=Timing(0.02))
        self.start(cmd)                                             # test bitince durur
        self.expect_sent(cmd)
        self.comm.stop(cmd)
        self.expect_not_sent(cmd, duration=0.1)

    def test_subscribe(self):
        sent = []
        self.comm.subscribe(MessageSent, sent.append)               # test bitince abonelik kalkar
        self.send(request(HOST, DEVICE, 0x10, direction=Direction.TX))
        self.comm.bus.flush()
        self.assertEqual(len([ev for ev in sent if isinstance(ev.message, request)]), 1)   # düğümün heartbeat'i de gönderir

    def test_with_steps(self):
        with step("Cihaz durum gönderir"):                          # trace'te başlık
            self.device(7)
        with step("Değer kontrolü"):
            self.expect_value(self.status, lambda s: s.comut[0] == 7, after=case_mark())


# ====================================================================== 2 Request / response (DUT IBIT)

class RequestResponseExamples(CommTestCase):
    def test_send_and_expect(self):
        self.dut.ensure(State.OPERATIONAL)
        status = self.dut.msgs["status"]
        cmd = dut_cmd(HOST, DEVICE, 0x51, direction=Direction.TX, command=1)     # IBIT iste
        values = self.send_and_expect(cmd, status, lambda s: s.ibit == 1, timeout=2.0, retries=1)
        self.assertEqual(values.mode, 2)


# ====================================================================== 3 Kurallar

@rule(dut_status)
def mode_is_known(values):
    if values.mode not in (0, 1, 2, 3, 7):
        return f"unknown mode {values.mode}"


@use_rules(mode_is_known)                                           # sınıftaki her test
class RuleExamples(CommTestCase):
    def setUp(self):
        super().setUp()
        self.status = dut_status(DEVICE, HOST, EXTRA_ID)
        self.tx = dut_status(DEVICE, HOST, EXTRA_ID, direction=Direction.TX)

    def test_class_rule_holds(self):
        self.tx.mode = 2
        self.device_sends(self.tx)
        self.expect_new(self.status)

    def test_rules_added_in_the_test(self):
        self.rules.add(Range(self.status, "mode", 0, 7), Counter(self.status, "messageCounter", wrap=256))
        for mode in (0, 1, 2):
            self.tx.mode = mode
            self.device_sends(self.tx)
        self.expect_value(self.status, lambda s: s.mode == 2, after=case_mark())

    @allow("integrity")                                             # bilerek bozuk paket
    def test_allow(self):
        bad = bytearray(self.tx.pack())
        bad[-1] ^= 0xFF
        self.adapter.inject(MyChannels.CONTROL, bytes(bad))
        time.sleep(0.05)

    def test_expect_violation(self):
        self.rules.expect_violation("mode_is_known", count=1)       # bu ihlal olmalı
        self.tx.mode = 5
        self.device_sends(self.tx)
        self.expect_new(self.status)

    def test_periodic_rule_with_dut(self):
        self.dut.ensure(State.OPERATIONAL)
        self.rules.add(Periodic(self.dut.msgs["status"], 0.02, tolerance=2.0))   # 20 ms ± tolerans
        time.sleep(0.2)


# ====================================================================== 4 Düğüm

class NodeExamples(CommTestCase):
    def setUp(self):
        super().setUp()
        self.motor = self.node("motor")

    def dut_commands(self, speed):
        self.motor.answer.has_sent()
        self.device_sends(motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=speed))

    def test_answer(self):
        self.dut_commands(30)
        self.expect_sent(self.motor.answer)
        self.assertEqual(self.motor.answer.speed, 30)

    def test_wrong_speed_scenario(self):
        self.motor.scenario = "wrong_speed"                         # sadece bu testte
        self.dut_commands(30)
        self.expect_sent(self.motor.answer)
        self.assertEqual(self.motor.answer.speed, 31)

    def test_no_answer_scenario(self):
        self.motor.scenario = "no_answer"
        self.dut_commands(30)
        self.expect_not_sent(self.motor.answer, duration=0.2)

    @spec(description="This test case verifies that; Motor answers the speed command of the DUT with the same "
                      "speed.", requirements=["SRS-101"], level=Level.HSI, technique=Technique.EP,
          preconditions=["Motor node is running"])
    def test_tc001_answer_speed(self):                              # kimlik: USAGE_UNITTEST-TC001
        with step("Hız komutu", requirements=["SRS-101"]):
            self.dut_commands(40)
            check(what="Motor Answer", expected=True, actual=self.comm.wait_sent(self.motor.answer) > 0, fatal=True)
            check(what="Motor Speed", expected=40, actual=self.motor.answer.speed)
            check(what="Motor Speed", expected=(35, 45), actual=self.motor.answer.speed, logic=Logic.IS_BETWEEN)
        # check başarısızsa test gövde bitince FAIL olur (CommTestCase = CheckedTestCase)

    def test_heartbeat_between_tests(self):
        self.motor.heartbeat.has_sent()
        self.expect_sent(self.motor.heartbeat)                      # bench reset'i düğümün periyodiğini durdurmaz


# ====================================================================== 5 Güç, elle adım, ön koşul, DUT

def dut_operational(bench):
    bench.dut.ensure(State.OPERATIONAL)


class PowerAndDutExamples(CommTestCase):
    def test_power(self):
        self.power.cycle(off_time=0.1)                              # PSU / popup / simülasyon: bench verir
        self.assertTrue(self.power.is_on)

    def test_manual(self):
        self.manual.step("Test kablosunu bağlayın")
        self.assertTrue(self.manual.verify("Ekranda açılış logosu görünüyor mu?"))

    @precondition(dut_operational)                                  # olmazsa test ERROR
    def test_ibit(self):
        self.assertTrue(self.dut.run_ibit().passed)


class CheckExamples(CommTestCase):
    phase = "operational"

    @spec(description="This test case verifies that; DUT reports mode 2 in its status message while it is "
                      "OPERATIONAL.", requirements=["SRS-104"], level=Level.HSI, technique=Technique.EP,
          preconditions=["DUT is OPERATIONAL"])
    def test_tc002_dut_mode(self):                                  # kimlik: USAGE_UNITTEST-TC002
        status = self.dut.msgs["status"]
        with step(requirements=["SRS-104"]):
            require(what="DUT State", expected="OPERATIONAL", actual=self.dut.state.name)
            verify(what="DUT Mode", msg=status, field="mode", expected=2, within=1.0, since=THIS_CASE)
            measure(what="Status Age", value=status.rx_age or 0.0, high=1.0, unit="s")


class PowerUpExamples(CommTestCase):
    phase = "powerup"                                               # DUT kapalı başlar

    def test_boot(self):
        self.dut.power_on()
        self.assertLess(self.dut.wait_state(State.OPERATIONAL, timeout=2.0), 2.0)


class PowerUpOnceExamples(CommTestCase):
    reset = "class"                                                 # bench sınıftan önce bir kez temizlenir

    @classmethod
    def setUpClass(cls):
        super().setUpClass()                                        # cls.bench, cls.comm, cls.dut hazır
        cls.status = cls.dut.msgs["status"]
        cls.start = cls.status.rx_history.mark()
        cls.dut.power_cycle()
        cls.op = cls.comm.wait_for(cls.status, lambda s: s.mode == 2, timeout=2.0, after=cls.start)

    def test_reaches_operational(self):
        self.assertIsNotNone(self.op)

    def test_boot_messages_in_history(self):
        boot = self.status.rx_history.between(self.start, self.op.seq)    # açılıştaki paketler (testler paylaşır)
        self.assertEqual(boot[-1].snapshot().mode, 2)


# ====================================================================== 6 Kanal → adaptör (istasyon)

class ChannelToAdapterExamples(unittest.TestCase):
    """Kendi bench'i (MixedBench): CONTROL, SER2 → HttpCom (sim); DIAG (ethernet.1) → UDP (127.0.0.1).
    Mesaj kanalını bilir, kanal mantıksal arayüzdür, sürücüyü istasyon söyler."""

    @classmethod
    def setUpClass(cls):
        cls.device = UdpDevice()
        cls.bench = MixedBench(cls.device).open()                   # iki sürücü: bench AdapterSet kurar
        cls.addClassCleanup(cls.device.close)
        cls.addClassCleanup(cls.bench.close)

    def setUp(self):
        self.bench.reset()
        self.addCleanup(self.bench.end_test)

    def test_table(self):
        self.assertEqual(self.bench.adapter.routes[MyChannels.DIAG], "udp")
        self.assertIs(self.bench.adapter.adapter_of(MyChannels.CONTROL), self.bench.adapters_by_name["sim"])

    def test_send_and_receive_over_udp(self):
        cmd = bambaşka(DEVICE, HOST, 0x41, direction=Direction.TX)  # DIAG → UDP
        self.bench.comm.send(cmd)
        wire, _ = self.device.sock.recvfrom(1000)
        self.assertTrue(wire.endswith(bytes(cmd)))
        answer = bambaşka(HOST, DEVICE, 0x42)
        answer.has_new()
        sent = bambaşka(HOST, DEVICE, 0x42, direction=Direction.TX)
        self.device.sock.sendto(MyChannels.DIAG.framing.envelope.on_send(sent.pack()),
                                self.bench.adapters_by_name["udp"].bound(MyChannels.DIAG))
        self.assertEqual(self.bench.comm.wait_new(answer, timeout=1.0), 1)


if __name__ == "__main__":
    unittest.main()
