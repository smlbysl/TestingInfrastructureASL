"""Simüle cihaz (yalnızca sim istasyonu): donanım yokken DEV'in yerine cevap verir.

    mode_command(mode)    -> mode_status(mode, error=0)
    data_request(item)    -> data_report(item, value=item * 1000)

Bench'in gönderdiklerini (MessageSent) dinler, cevabı sahte HttpCom'a inject eder: test kodu gerçek
istasyondakiyle aynıdır, cevabı lab1'de gerçek cihaz verir.
"""

from asl_testing import Direction, MessageSent
from dev.messages import data_report, data_request, mode_command, mode_status


class SimDevice:
    def __init__(self, adapter):
        self.adapter = adapter
        tx = {"direction": Direction.TX}                    # cihaz tarafı: RX mesajlarını o gönderir
        self._status, self._report = mode_status(**tx), data_report(**tx)

    def attach(self, comm):
        return comm.bus.subscribe(MessageSent, self._on_sent, name="SimDevice")

    def _on_sent(self, event) -> None:
        msg = event.snapshot()                              # gönderilen paketin değerleri
        if isinstance(msg, mode_command):
            self._status.mode, self._status.error = msg.mode, 0
            self._send(self._status)
        elif isinstance(msg, data_request):
            self._report.item, self._report.value = msg.item, msg.item * 1000
            self._send(self._report)

    def _send(self, msg) -> None:
        self.adapter.inject(msg.channel, msg.pack())
