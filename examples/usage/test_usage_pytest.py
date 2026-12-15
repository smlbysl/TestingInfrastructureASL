"""Kullanım örnekleri (pytest). Her test bir arayüzü kısa bir senaryoyla gösterir.

    pytest examples/usage/test_usage_pytest.py           # demo bench (simülasyon + motor düğümü)

Bölümler:
    1 Mesaj arayüzü        alanlar, pack, has_new, rx_history (mark / since / between / last), wait_for, callout
    2 Comm                  send, start / stop, wait_sent, wait_new, subscribe, on_receive, unknown
    3 Adaptör               filtre ve config (HttpCom)
    4 Kurallar              hazır kurallar, @rule, @use_rules, @allow, suspended, expect_violation, when
    5 Düğüm (Node)          cevap, senaryo değiştirme, testler arası periyodik
    6 Güç ve elle adımlar   bench.power, bench.manual
    7 Ön koşul              @precondition
    8 DUT                   ensure, wait_state, IBIT, fazlar
    9 Rapor                 @spec, step(requirements), check(Logic), expect / require / verify / measure,
                            test durumu kimliği (USAGE_PYTEST-TC001)
    10 Sınıf kapsamlı reset reset = "class"
    11 Kanal → adaptör      istasyon: hangi arayüz hangi sürücüden (AdapterSet)
    12 Hata enjeksiyonu     msg.inject(Fault...): bozuk CRC, yanlış uzunluk, bit

Fixture'lar (asl_testing eklentisi): bench, comm (her test temiz başlar), adapter, rules, dut.
"""

import time

import pytest

from asl_testing import (THIS_CASE, case_mark, Direction, EthernetConfig, Fault, InvalidReceived, Kind, Level, Logic, MessageReceived,
                         MessageSent, RxTimeout, Technique, Timing, allow, check, measure, precondition, require, rule,
                         spec, step, use_rules, verify)
from asl_testing.bench.dut import State
from asl_testing.testing.rules import Counter, InList, NotReceived, Range, Received, Sent, when
from examples.usage.helpers import (CMD_ID, DEVICE, EXTRA_ID, HOST, MOTOR, STATUS_ID, MixedBench, UdpDevice,
                                    device_sends)
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka, comut, dut_cmd, dut_status, motor_cmd, request


# ====================================================================== 1 Mesaj arayüzü

def test_message_fields_and_pack():
    cmd = motor_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX)   # gönderilecek mesaj
    cmd.speed = 120                                                 # alan yaz
    cmd.cmd.mode = 2                                                # bit alanı
    raw = cmd.pack()                                                # uzunluk, sayaç, CRC hesaplanır
    assert len(raw) == cmd.wire_size()
    values = cmd.snapshot()                                         # tek seferde kopya: alanlar birlikte okunur
    assert (values.speed, values.cmd.mode) == (120, 2)


def test_has_new_and_last_values(comm, adapter):
    status = comut(DEVICE, HOST, STATUS_ID)                         # alınacak mesaj (RX)
    status.has_new()                                                # eski sayacı sıfırla
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    tx.comut[0] = 7
    device_sends(adapter, tx)
    assert comm.wait_new(status, timeout=1.0) == 1                  # yeni paket sayısı
    assert status.comut[0] == 7                                     # mesaj nesnesi son paketin değerlerini tutar


def test_history_mark_since_between(comm, adapter):
    status = comut(DEVICE, HOST, STATUS_ID, history=100)            # son 100 paket saklanır
    start = status.rx_history.mark()                                # "şu an"
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    for value in (1, 2, 3):
        tx.comut[0] = value
        device_sends(adapter, tx)
    assert comm.wait_for(status, lambda s: s.comut[0] == 3, timeout=1.0, after=start)
    records = status.rx_history.since(start)                        # start'tan sonra gelenler, eskiden yeniye
    assert [r.snapshot().comut[0] for r in records] == [1, 2, 3]
    first_two = status.rx_history.between(start, records[1].seq)    # iki işaret arası
    assert len(first_two) == 2
    last = status.rx_history.last()                                 # son kayıt: seq, timestamp, host_time
    assert last.snapshot().comut[0] == 3 and last.host_time >= records[0].host_time


def test_wait_for_condition(comm, adapter):
    status = comut(DEVICE, HOST, STATUS_ID)
    mark = status.rx_history.mark()                                 # istekten ÖNCE işaret al: hızlı cevap kaçmaz
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    tx.comut[0] = 42
    device_sends(adapter, tx)
    rec = comm.wait_for(status, lambda s: s.comut[0] == 42, timeout=1.0, after=mark)
    assert rec is not None and rec.snapshot().comut[0] == 42        # None: süre doldu


def test_on_receive_callout(comm, adapter):
    status = comut(DEVICE, HOST, STATUS_ID)
    seen = []
    status.on_receive(lambda msg: seen.append(msg.comut[0]))        # RX thread'inde, her geçerli pakette
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    tx.comut[0] = 5
    device_sends(adapter, tx)
    assert comm.wait_new(status, timeout=1.0)
    assert seen == [5]


def test_periodic_rx_timeout(comm):
    status = comut(DEVICE, HOST, STATUS_ID, rx=Timing(0.05, tolerance=2))   # 50 ms'de bir gelmeli
    timeouts = []
    comm.subscribe(RxTimeout, timeouts.append)                      # gelmezse RxTimeout olayı
    time.sleep(0.3)
    assert any(ev.message is status for ev in timeouts)


# ====================================================================== 2 Comm

def test_send_once(comm):
    req = request(HOST, DEVICE, 0x10, direction=Direction.TX)
    assert comm.send(req)                                           # False: HttpCom isteği başarısız (LinkError)
    assert req.has_sent() == 1


def test_periodic_start_stop(comm):
    cmd = motor_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX, tx=Timing(0.02))   # 20 ms periyot
    comm.start(cmd)
    assert comm.wait_sent(cmd, timeout=0.5) >= 1
    cmd.speed = 300                                                 # bir sonraki gönderimde yeni değer gider
    comm.stop(cmd)
    # durdurmayı unutsan da test bitince bench durdurur


def test_start_all_on_a_channel(comm):
    a = motor_cmd(HOST, DEVICE, 0x30, direction=Direction.TX, tx=Timing(0.05))
    b = motor_cmd(HOST, DEVICE, 0x31, direction=Direction.TX, tx=Timing(0.05))
    started = comm.start_all(MyChannels.CONTROL)                    # kanaldaki tüm periyodik TX mesajları
    assert a in started and b in started
    assert comm.stop_all(MyChannels.CONTROL)


def test_subscribe_to_events(comm, adapter):
    sent, received = [], []
    comm.subscribe(MessageSent, sent.append)                        # her gönderim
    status = comut(DEVICE, HOST, STATUS_ID)
    comm.on_receive(status, received.append)                        # yalnız bu mesajın paketleri
    comm.send(request(HOST, DEVICE, 0x10, direction=Direction.TX))
    device_sends(adapter, comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX))
    assert comm.wait_new(status, timeout=1.0)
    comm.bus.flush()                                                # aboneler eldeki olayları işlesin
    assert any(isinstance(ev.message, request) for ev in sent)
    assert received and received[0].snapshot().messageId == STATUS_ID


def test_unknown_frames(comm, adapter, rules):
    rules.allow("nounknown")                                        # bilerek tanımsız paket: kural sadece uyarır
    adapter.inject(MyChannels.CONTROL, b"\x99" * 12)
    deadline = time.monotonic() + 1.0
    while not comm.unknown and time.monotonic() < deadline:
        time.sleep(0.01)
    assert comm.unknown[0].channel is MyChannels.CONTROL


# ====================================================================== 3 Adaptör

def test_adapter_filter(adapter):
    status = comut(DEVICE, HOST, STATUS_ID)
    adapter.add_filter(status)                                      # HttpCom sadece bu imzayı alır
    kind, groups = adapter.get_filter(status)
    assert kind == "INCLUSIVE" and len(groups) == 1
    adapter.clear_filter(status)
    assert adapter.get_filter(status)[0] == "NONE"


def test_adapter_config(adapter):
    adapter.set_config(MyChannels.DIAG, EthernetConfig(maxMessageSize=512))  # protokolün config sınıfı
    adapter.set_config(MyChannels.CONTROL, baudRate=115200)                 # ya da tek anahtar
    assert adapter.get_config(MyChannels.CONTROL)["baudRate"] == 115200


# ====================================================================== 4 Kurallar

@rule(comut)                                                        # comut'un her geçerli paketinde çalışır
def first_word_small(values):
    if values.comut[0] > 1000:
        return f"comut[0] = {values.comut[0]}"                      # ihlal sebebi; None: sorun yok


@rule(events=[InvalidReceived], severity="warn")                    # mesaj yerine olay: fn olayı alır
def report_invalid(event):
    return f"invalid packet on {event.channel}"


@use_rules(first_word_small)                                        # bu testte kural da kontrol edilir
def test_function_rule(comm, adapter):
    status = comut(DEVICE, HOST, STATUS_ID)
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    tx.comut[0] = 10                                                # 1000'den büyük olsaydı test FAIL olurdu
    device_sends(adapter, tx)
    assert comm.wait_new(status, timeout=1.0)


@use_rules(first_word_small)
class TestRulesOnAClass:                                            # sınıftaki her testte geçerli
    def test_small_value(self, comm, adapter):
        status = comut(DEVICE, HOST, STATUS_ID)
        tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
        tx.comut[0] = 999
        device_sends(adapter, tx)
        assert comm.wait_new(status, timeout=1.0)

    def test_no_packet(self, comm):
        pass                                                        # paket yoksa kural da ihlal görmez


def test_ready_rules(comm, adapter, rules):
    status = dut_status(DEVICE, HOST, EXTRA_ID)
    rules.add(Range(status, "mode", 0, 7),                          # alan aralıkta
              InList(status, "pbit", [0, 1, 2]),                     # alan listede
              Counter(status, "messageCounter", wrap=256),          # sayaç birer artar
              Received(status, within=1.0))                         # test başından 1 s içinde gelir
    tx = dut_status(DEVICE, HOST, EXTRA_ID, direction=Direction.TX)
    for mode in (0, 1, 2):
        tx.mode = mode
        device_sends(adapter, tx)                                   # pack() her seferinde sayacı artırır
    assert comm.wait_for(status, lambda s: s.mode == 2, timeout=1.0, after=case_mark())


def test_send_rule(comm, rules):
    req = request(HOST, DEVICE, 0x10, direction=Direction.TX)
    rules.add(Sent(req))                                            # test boyunca en az bir kez gönderilmeli
    comm.send(req)


def test_not_received_rule(comm, rules):
    rules.add(NotReceived(comut(DEVICE, HOST, 0x66), during=0.2))  # ilk 0.2 s içinde gelmemeli
    time.sleep(0.25)


@allow("integrity")                                                 # bilerek bozuk CRC: kural sadece uyarır
@use_rules(report_invalid)                                          # "warn" kural: sadece raporda
def test_allow_a_rule(comm, adapter):
    bad = bytearray(comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX).pack())
    bad[-1] ^= 0xFF
    comut(DEVICE, HOST, STATUS_ID)
    adapter.inject(MyChannels.CONTROL, bytes(bad))
    time.sleep(0.05)


def test_expect_violation(comm, adapter, rules):
    rules.expect_violation("integrity", count=1)                    # bu ihlal OLMALI (olmazsa FAIL)
    bad = bytearray(comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX).pack())
    bad[-1] ^= 0xFF
    comut(DEVICE, HOST, STATUS_ID)
    adapter.inject(MyChannels.CONTROL, bytes(bad))
    time.sleep(0.05)


def test_suspend_a_rule_in_a_block(comm, adapter, rules):
    status = comut(DEVICE, HOST, STATUS_ID)
    rules.add(Counter(status, "messageCounter", wrap=256))
    tx = comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
    with rules.suspended("counter"):                                # blok içinde kural olay görmez
        tx.messageCounter.val = 100                                 # sayaç atlıyor: kural kapalıyken sorun değil
        device_sends(adapter, tx)
        assert comm.wait_new(status, timeout=1.0)


def test_conditional_rule(comm, adapter, rules):
    comut(DEVICE, HOST, STATUS_ID)
    motor_running = {"on": False}
    rules.add(when(lambda: motor_running["on"]).then(Range(comut, "messageCounter", 0, 255)))   # sadece koşul doğruyken
    motor_running["on"] = True
    device_sends(adapter, comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX))
    time.sleep(0.05)


def test_violations_so_far(comm, adapter, rules):
    rules.allow("integrity")
    bad = bytearray(comut(DEVICE, HOST, STATUS_ID, direction=Direction.TX).pack())
    bad[-1] ^= 0xFF
    comut(DEVICE, HOST, STATUS_ID)
    adapter.inject(MyChannels.CONTROL, bytes(bad))
    time.sleep(0.05)
    assert rules.violations("integrity")                            # şu ana kadarki ihlaller (rapordan da görülür)


# ====================================================================== 5 Düğüm (Node)

def test_node_answers(comm, adapter, bench):
    motor = bench.node("motor")                                     # bench'in simüle ettiği motor birimi
    motor.answer.has_sent()
    cmd = motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=50)
    device_sends(adapter, cmd)                                      # DUT motora komut gönderdi
    assert comm.wait_sent(motor.answer, timeout=1.0)                # düğüm cevap verdi
    assert motor.answer.speed == 50


def test_node_scenario_no_answer(comm, adapter, bench):
    motor = bench.node("motor")
    motor.scenario = "no_answer"                                    # bu test için hata senaryosu
    motor.answer.has_sent()
    device_sends(adapter, motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=50))
    assert not comm.wait_sent(motor.answer, timeout=0.3)


def test_node_back_to_normal_after_a_test(comm, bench):
    assert bench.node("motor").scenario == "normal"                 # önceki testin değişikliği geri alındı


def test_node_periodic_runs_between_tests(comm, bench):
    heartbeat = bench.node("motor").heartbeat                       # düğüm on_open'da başlattı
    heartbeat.has_sent()
    assert comm.wait_sent(heartbeat, timeout=0.5)                   # reset durdurmadı: hâlâ gönderiliyor


# ====================================================================== 6 Güç ve elle adımlar

def test_power_on_off_cycle(bench):
    bench.power.off()                                               # PSU, operatör (popup) ya da simülasyon:
    bench.power.on()                                                # test aynı, bench hangisini verdiyse
    bench.power.cycle(off_time=0.1)                                 # kapa, bekle, aç
    assert bench.power.is_on


def test_manual_step_and_verify(bench):
    bench.manual.step("Loopback kablosunu takın")                   # popup: Tamam'a basılınca devam
    assert bench.manual.verify("Ön paneldeki LED yeşil mi?")       # Evet / Hayır; cevap trace'e yazılır


# ====================================================================== 7 Ön koşul

def dut_operational(bench):
    """DUT çalışır durumda (değilse açar, bekler); olmazsa hata fırlatır."""
    bench.dut.ensure(State.OPERATIONAL)


def motor_alive(bench):
    """Motor düğümünün heartbeat'i gidiyor mu; False dönerse ön koşul sağlanmadı."""
    return bench.comm.wait_sent(bench.node("motor").heartbeat, timeout=0.5) > 0


@precondition(dut_operational, motor_alive)                         # sırayla; biri olmazsa test ERROR (FAIL değil)
def test_with_preconditions(comm, bench):
    assert bench.dut.state is State.OPERATIONAL


# ====================================================================== 8 DUT

def test_dut_ensure_and_ibit(dut):
    dut.ensure(State.OPERATIONAL)                                   # kapalıysa açar, FAULT ise güç çevrimi
    result = dut.run_ibit()                                         # IBIT ister, sonucu bekler
    assert result.passed


@pytest.mark.phase("powerup")                                       # dut kapalı başlar; test açar
def test_dut_boot_time(dut):
    dut.power_on()
    waited = dut.wait_state(State.OPERATIONAL, timeout=2.0)         # beklenen süre (s)
    assert waited < 2.0
    assert dut.boot.as_dict()                                       # açılış süreleri (rapora da yazılır)


@pytest.mark.phase("operational")                                   # dut OPERATIONAL başlar
def test_dut_status_message(dut):
    status = dut.msgs["status"]                                     # DUT'un durum mesajı (messages())
    assert dut.comm.wait_for(status, lambda s: s.mode == 2, timeout=1.0, after=case_mark())


# ====================================================================== 9 Rapor

@spec(id="EX-001", title="Motor komutuna cevap", requirements=["SRS-MOT-010"],
      description="Motor birimi DUT'un hız komutunu aynı hızla cevaplar.")
def test_with_spec_and_steps(comm, adapter, bench):
    motor = bench.node("motor")
    with step("DUT hız komutu gönderir"):                           # trace'te başlık
        motor.answer.has_sent()
        device_sends(adapter, motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=80))
    with step("Motor aynı hızla cevaplar"):
        assert comm.wait_sent(motor.answer, timeout=1.0)
        assert motor.answer.speed == 80


@spec(description="This test case verifies that; Motor answers the speed command of the DUT with the same speed "
                  "within 1 s.",
      requirements=["SRS-101", "SRS-102"], level=Level.HSI, technique=Technique.EP,
      preconditions=["Motor node is running", "Motor speed is 0"], suite="Motor")
def test_tc001_motor_answers_speed(comm, adapter, bench):          # kimlik: USAGE_PYTEST-TC001 (dosya + tc001)
    motor = bench.node("motor")
    with step("DUT hız komutu gönderir", requirements=["SRS-101"]):
        motor.answer.has_sent()
        started = time.monotonic()
        device_sends(adapter, motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=80))
        sent = comm.wait_sent(motor.answer, timeout=1.0)
        check(what="Motor Answer", expected=True, actual=sent > 0, fatal=True)     # yoksa devamı anlamsız
        check(what="Motor Speed", expected=80, actual=motor.answer.speed)          # başarısızsa test sonda FAIL
    with step("Cevap süresi", requirements=["SRS-102"]):
        check(what="Motor Answer Time", expected=(0.0, 1.0), actual=time.monotonic() - started,
              logic=Logic.IS_BETWEEN)


@spec(description="This test case verifies that; Motor rejects a speed command out of the range [-100, 100].",
      requirements=["SRS-103"], level="HSI", technique=["BVA"], kinds=[Kind.ROBUSTNESS],
      preconditions=["Motor node is running"])
@pytest.mark.parametrize("speed", [-101, 101], ids=["OFF_below_-101", "OFF_above_101"])
def test_tc002_motor_speed_out_of_range(speed):                     # parametreler aynı kimlik: USAGE_PYTEST-TC002
    with step(requirements=["SRS-103"]):
        check(what=f"Motor Speed Command for speed={speed}", expected=(-100, 100), actual=speed,
              logic=Logic.IS_NOT_BETWEEN)


@spec(description="This test case verifies that; DUT reports mode 2 in its status message while it is OPERATIONAL.",
      requirements=["SRS-104"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])
@pytest.mark.phase("operational")
def test_tc003_dut_mode_in_status(dut):
    status = dut.msgs["status"]
    with step("Durum mesajı", requirements=["SRS-104"]):
        require(what="DUT State", expected="OPERATIONAL", actual=dut.state.name)      # olmazsa ERROR, test durur
        verify(what="DUT Mode", msg=status, field="mode", expected=2, within=1.0,
               since=THIS_CASE)                                     # test başından beri geçmişe de bakar
        measure(what="Status Age", value=status.rx_age or 0.0, high=1.0, unit="s")      # rapora ölçüm + limit
    with step("IBIT komutu", requirements=["SRS-104"]):
        cmd = dut_cmd(HOST, DEVICE, 0x51, direction=Direction.TX, command=1)
        dut.comm.send(cmd)
        verify(what="IBIT Result", msg=status, field="ibit", expected=1, within=2.0,
               since=cmd)                                           # yalnızca komuttan sonra gelenler


# ====================================================================== 10 Sınıf kapsamlı reset

class TestPowerUpOnce:
    """reset = "class": bench sınıftan önce bir kez temizlenir; testler mesajları ve geçmişi paylaşır.
    Açılışı bir kez yapıp birkaç testte incelemek için."""
    reset = "class"

    @pytest.fixture(scope="class", autouse=True)
    @classmethod
    def boot(cls, bench):
        cls.status = bench.dut.msgs["status"]
        cls.start = cls.status.rx_history.mark()
        bench.dut.power_cycle()                                     # bir kez kapat / aç
        cls.op = bench.comm.wait_for(cls.status, lambda s: s.mode == 2, timeout=2.0, after=cls.start)

    def test_reaches_operational(self, comm):
        assert self.op is not None

    def test_boot_messages_in_history(self, comm):
        boot = self.status.rx_history.between(self.start, self.op.seq)   # açılış boyunca gelenler
        assert [r.snapshot().mode for r in boot][-1] == 2


# ====================================================================== 11 Kanal → adaptör

@pytest.fixture(scope="module")
def mixed():
    """Kendi bench'i: CONTROL, SER2 → via sim; DIAG (ethernet.1) → via udp (127.0.0.1). Eşleme istasyonda."""
    device = UdpDevice()
    bench = MixedBench(device).open()                               # iki sürücü: bench AdapterSet kurar
    yield bench, device
    bench.close()
    device.close()


def test_which_adapter_carries_a_channel(mixed):
    bench, _ = mixed
    assert bench.station.via_of(MyChannels.DIAG) == "udp"                  # istasyon: ethernet.1 → via udp
    assert bench.adapter.routes[MyChannels.DIAG] == "udp"                  # kanal → adaptör tablosu
    assert bench.adapter.adapter_of(MyChannels.CONTROL) is bench.adapters_by_name["sim"]


def test_message_goes_through_its_channels_adapter(mixed):
    bench, device = mixed
    bench.reset()
    cmd = bambaşka(DEVICE, HOST, 0x41, direction=Direction.TX)     # kanalı DIAG (mesaj tanımında)
    bench.comm.send(cmd)                                            # DIAG → UDP adaptörü → cihaz
    wire, _ = device.sock.recvfrom(1000)
    assert wire.endswith(bytes(cmd))                                # önünde DIAG'ın 8 baytlık başlığı
    answer = bambaşka(HOST, DEVICE, 0x42)
    answer.has_new()
    sent = bambaşka(HOST, DEVICE, 0x42, direction=Direction.TX)
    device.sock.sendto(MyChannels.DIAG.framing.envelope.on_send(sent.pack()),
                       bench.adapters_by_name["udp"].bound(MyChannels.DIAG))
    assert bench.comm.wait_new(answer, timeout=1.0) == 1            # UDP'den gelen paket aynı Comm'da
    bench.end_test()


# ====================================================================== 12 Hata enjeksiyonu

def test_fault_bad_checksum(comm, adapter):
    cmd = motor_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX, speed=10)
    cmd.inject(Fault.bad_checksum())                                # yalnızca sonraki gönderim
    comm.send(cmd)
    bad = bytes(adapter.posted[-1][2]["message"])
    assert not motor_cmd(HOST, DEVICE, CMD_ID).validate(bad)        # karşı taraf reddetmeli
    comm.send(cmd)                                                  # times=1: artık doğru
    assert motor_cmd(HOST, DEVICE, CMD_ID).validate(bytes(adapter.posted[-1][2]["message"]))


def test_fault_combined_and_until_removed(comm, adapter):
    cmd = motor_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX)
    cmd.inject(Fault.bad_length(+2) + Fault.extra(b"\x00", times=None))   # kaldırılana kadar
    comm.send(cmd)
    comm.send(cmd)
    cmd.inject(None)
