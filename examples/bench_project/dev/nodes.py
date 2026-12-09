"""Düğümler: bench'in simüle ettiği birimler. İki farklı yapı:

    SensorNode  "sensor"   CEVAP VEREN düğüm: DUT bus_poll ile sorar, düğüm bus_reply ile cevaplar.
                           Test davranışı değiştirir: scenario = "no_answer" / "stuck", readings = {...}.
    ClockNode   "clock"    PERİYODİK düğüm: clock_tick'i kendi basar (koşu boyunca, testler arasında da),
                           her gönderimde zaman artar (on_send callout'u); DUT'un clock_ack'ini sayar.

Test bitince düğümün testte değişen özellikleri sınıf değerine döner (bench.reset).
"""

from asl_testing import Node, Timing, on
from dev.messages import bus_poll, bus_reply, clock_ack, clock_tick


class SensorNode(Node):
    name = "sensor"
    scenario = "normal"                 # "normal" | "no_answer" (sessiz) | "stuck" (hep aynı değer)
    readings = {0: 100, 1: 200, 2: 300}
    stuck_value = 0xFFFF

    def messages(self):
        return {"poll": bus_poll(),             # RX: DUT'un sorusu (düğüm bunu dinler)
                "reply": bus_reply()}           # TX: cevap

    @on(bus_poll)                       # DUT'tan gelen her geçerli bus_poll
    def answer(self, poll):
        if self.scenario == "no_answer":
            return
        self.reply.sensor = poll.sensor
        self.reply.value = self.stuck_value if self.scenario == "stuck" else self.readings.get(poll.sensor, 0)
        self.send(self.reply)


class ClockNode(Node):
    name = "clock"
    period = 0.05

    def messages(self):
        return {"tick": clock_tick(tx=Timing(self.period)),     # TX: periyodik zaman
                "ack": clock_ack()}                            # RX: DUT'un onayı

    def on_open(self):
        self.acks = 0
        self.tick.on_send(self._advance)            # her gönderimden önce zaman bir artar
        self.start(self.tick)                       # koşu boyunca periyodik

    def _advance(self, msg):
        msg.time = (msg.time + 1) & 0xFFFFFFFF

    @on(clock_ack)
    def acknowledged(self, ack):
        self.acks += 1
