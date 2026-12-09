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

from asl_testing import Bench, FakeHttpComAdapter, Udp, UdpAdapter  # noqa: E402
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
    """Kanal hangi adaptörden gider? Mesaj kanalını bilir (ser_cmd → SER2); kanalın adaptörünü bench söyler:
    her adaptörün kurucusuna verilen kanallar. Burada CONTROL ve DIAG HttpCom'dan (simülasyon), SER2 UDP'den.
    Gerçek istasyonda UDP yerine SerialAdapter({MyChannels.SER2: SerialPort("COM6")}) yazılır; test değişmez."""

    projects = [ProjectBase]

    def __init__(self, device: UdpDevice):
        super().__init__()
        self.device = device

    def adapters(self):
        return {
            "httpcom": FakeHttpComAdapter(channels=[MyChannels.CONTROL, MyChannels.DIAG]),
            "udp":     UdpAdapter({MyChannels.SER2: Udp(local=(LOCAL, 0), remote=self.device.address)}),
        }


__all__ = ["DEVICE", "HOST", "MOTOR", "CMD_ID", "STATUS_ID", "EXTRA_ID", "device_sends", "MixedBench", "UdpDevice"]
