"""Örneklerin ortak tanımları: kimlikler ve simülasyonda "cihaz gönderdi" yardımcısı."""

from projects.example_project.dut import DEVICE, HOST          # 0x0002 DUT, 0x0001 test (HttpCom)
from projects.example_project.nodes import MOTOR, CMD_ID        # 0x0003 motor düğümü, 0x30 komut

STATUS_ID = 0x20            # cihazın comut durum mesajı
EXTRA_ID = 0x55             # örneklerde kullanılan ikinci dut_status (DUT'un kendi 0x50'sine karışmaz)


def device_sends(adapter, msg):
    """Simülasyon (FakeHttpComAdapter): msg cihazdan gelmiş gibi alınır. Gerçek HttpCom'da cihaz kendisi gönderir."""
    ch = msg.channel
    adapter.inject(ch, ch.framing.envelope.on_send(msg.pack()))


__all__ = ["DEVICE", "HOST", "MOTOR", "CMD_ID", "STATUS_ID", "EXTRA_ID", "device_sends"]
