"""Örneklerin ortak tanımları: kimlikler ve simülasyonda "cihaz gönderdi" yardımcısı."""

from projects.example_project.dut import DEVICE, HOST          # 0x0002 DUT, 0x0001 test (HttpCom)
from projects.example_project.nodes import MOTOR, CMD_ID        # 0x0003 motor düğümü, 0x30 komut

STATUS_ID = 0x20            # cihazın comut durum mesajı
EXTRA_ID = 0x55             # örneklerde kullanılan ikinci dut_status (DUT'un kendi 0x50'sine karışmaz)


def device_sends(adapter, msg):
    """Simülasyon (FakeHttpComAdapter): msg cihazdan gelmiş gibi alınır. Gerçek HttpCom'da cihaz kendisi gönderir."""
    ch = msg.channel
    adapter.inject(ch, ch.framing.envelope.on_send(msg.pack()))


# ---------------------------------------------------------------------- kanal → adaptör (birden fazla adaptör)

import socket                                                       # noqa: E402

from asl_testing import Bench, Station                              # noqa: E402
from projects.example_project.channels import MyChannels           # noqa: E402
from projects.example_project.header import ProjectBase            # noqa: E402

LOCAL = "127.0.0.1"


class UdpDevice:
    """Karşı uç (gerçekte bir PC): 127.0.0.1 üzerinde bir UDP soketi."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((LOCAL, 0))
        self.sock.settimeout(2.0)
        self.address = self.sock.getsockname()

    def close(self):
        self.sock.close()


class MixedBench(Bench):
    """Kanal hangi adaptörden gider? Mesaj kanalını bilir (bambaşka → DIAG); kanal yalnızca mantıksal addır
    (DIAG = "ethernet.1"). İstasyon dosyasında her arayüz tek satırdır: via (taşıyan) + o hattın ayarları.
    Burada dosya yerine aynı içerik sözlükle: CONTROL ve SER2 HttpCom simülasyonunda (via sim), DIAG UDP'de
    (127.0.0.1). Gerçek istasyonda bu stations/<ad>.toml dosyasıdır:

        [interfaces]
        "rs422.0"    = { via = "sim" }
        "rs422.2"    = { via = "sim" }
        "ethernet.1" = { via = "udp", ip = "127.0.0.1", port = 5000, local_port = 0 }
    """

    projects = [ProjectBase]
    channels = MyChannels

    def __init__(self, device: UdpDevice):
        ip, port = device.address
        super().__init__(station=Station("mixed", {"interfaces": {
            "rs422.0": {"via": "sim"},
            "rs422.2": {"via": "sim"},
            "ethernet.1": {"via": "udp", "ip": ip, "port": port, "local_ip": LOCAL, "local_port": 0},
        }}))


__all__ = ["DEVICE", "HOST", "MOTOR", "CMD_ID", "STATUS_ID", "EXTRA_ID", "device_sends", "MixedBench", "UdpDevice"]
