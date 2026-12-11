"""TIF over Comm.

- TifMessageTests: the two TIF messages on the fake UTS (no target needed).
- TifSimulatorTests: the TIF PC simulator plays the device. A small bridge moves TIF payloads
  between the fake UTS and the simulator's UDP port, so the whole path is real: Tif client ->
  TifTransport -> Comm -> UTS link -> target TIF core and back.
  Needs the simulator built in the TIF repository (`make sim` there); skipped otherwise.
  TIF_ROOT points to that repository (default: ../insrumentationandxcp next to this one).
"""
import os
import socket
import struct
import subprocess
import threading
import time
import unittest

from events import MessageSent
from generic.enumerations import Direction
from project import testing
from project.channels import MyChannels
from project.testing import CommTestCase, TifTestCase, device_send, wait_until
from project.tif import MSG_TIF_RSP, TIF_DEST, TIF_SRC, tif_root, tif_rsp


class TifMessageTests(CommTestCase):
    def test_command_payload_goes_out_on_the_line(self):
        before = len(self.comm.uts.sent)
        testing.tif_transport.send(b"\x01\x05\x00\x01")
        link, wire = self.comm.uts.sent[before]
        self.assertIs(link, MyChannels.CONTROL.link)                 # RS-422 in this project
        cmd = testing.tif_transport.cmd
        self.assertEqual(len(wire), cmd.wire_size())
        self.assertEqual(wire[type(cmd).payload.offset:][:4], b"\x01\x05\x00\x01")

    def test_response_payload_reaches_recv(self):
        testing.tif_transport.flush()
        device = tif_rsp(TIF_DEST, TIF_SRC, MSG_TIF_RSP, direction=Direction.TX)
        device.set_data(b"\x02\x05\x00\x01\x00")
        device_send(self.comm, device)
        self.assertEqual(testing.tif_transport.recv(1.0), b"\x02\x05\x00\x01\x00")

    def test_listener_survives_reset(self):
        self.comm.reset()
        self.test_response_payload_reaches_recv()


SIM = os.path.join(tif_root(), "build", "sim_main")
MSG_TIF_CMD_UDP, MSG_TIF_RSP_UDP = 0x7F01, 0x7F02                  # ids of the simulator's UDP ICD
MSG_STATUS_REQ, MSG_STATUS_RSP = 0x1001, 0x1002


class SimBridge:
    """Device side for the fake UTS: TIF commands -> simulator (UDP), simulator responses -> UTS."""

    def __init__(self, comm):
        self.comm = comm
        self.port = 17000 + os.getpid() % 2000
        self.proc = subprocess.Popen([SIM, str(self.port)], stdout=subprocess.PIPE)
        assert self.proc.stdout.readline().decode().startswith("READY")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.05)
        self.status = []
        self.run = True
        self.thread = threading.Thread(target=self._from_sim, daemon=True)
        self.thread.start()

    def attach(self):
        """Per test: comm.reset() removes listeners added after the baseline."""
        self.comm.subscribe(MessageSent, self._to_sim, where=testing.tif_transport.cmd)

    def _to_sim(self, event):
        self.sock.sendto(struct.pack("<H", MSG_TIF_CMD_UDP) + event.snapshot().data(), ("127.0.0.1", self.port))

    def _from_sim(self):
        answer = tif_rsp(TIF_DEST, TIF_SRC, MSG_TIF_RSP, direction=Direction.TX)
        while self.run:
            try:
                d, _ = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                return
            msg_id = struct.unpack_from("<H", d)[0]
            if msg_id == MSG_TIF_RSP_UDP:
                answer.set_data(d[2:])
                self.comm.uts.inject(answer.channel.link, answer.pack())
            elif msg_id == MSG_STATUS_RSP:
                self.status.append(d[2:])

    def app_status(self):
        """The simulated application's outputs (its own project message, outside TIF)."""
        self.status.clear()
        self.sock.sendto(struct.pack("<H", MSG_STATUS_REQ), ("127.0.0.1", self.port))
        assert wait_until(lambda: self.status)
        speed, mode, adc, cycles, gain = struct.unpack("<fBhIf", self.status[-1])
        return dict(speed=speed, mode=mode, adc=adc, cycles=cycles, gain=gain)

    def close(self):
        self.run = False
        self.proc.terminate()
        self.proc.wait()
        self.proc.stdout.close()
        self.thread.join(1.0)
        self.sock.close()


@unittest.skipUnless(os.path.isfile(SIM), f"TIF simulator not built: {SIM}")
class TifSimulatorTests(TifTestCase):
    bridge = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bridge = SimBridge(cls.comm)

    @classmethod
    def tearDownClass(cls):
        cls.bridge.close()

    def setUp(self):
        self.bridge.attach()
        super().setUp()

    def test_connect_checks_the_def_file(self):
        self.assertEqual(self.tif.info["level"], 2)
        self.assertEqual(self.tif.info["num_points"], 7)
        self.assertTrue(self.tif.status()["unlocked"])

    def test_override_changes_the_application(self):
        self.tif.override("NAV_MODE", 9)
        self.assertTrue(wait_until(lambda: self.bridge.app_status()["mode"] == 9, timeout=1.0))
        self.tif.clear_override("NAV_MODE")
        self.assertTrue(wait_until(lambda: self.bridge.app_status()["mode"] != 9, timeout=1.0))

    def test_subscribe_delivers_samples(self):
        self.tif.subscribe("NAV_CYCLES", "EV_TASK_10MS")
        self.tif.poll(0.3)
        values = [v for p, _, v in self.tif.samples if p is not None and p.name == "NAV_CYCLES"]
        self.assertGreater(len(values), 5)
        self.assertEqual(values, sorted(values))                    # a cycle counter only grows

    def test_tif_traffic_is_on_the_line(self):
        before = len(self.comm.uts.sent)
        self.tif.status()
        sent = [w for link, w in self.comm.uts.sent[before:] if link is MyChannels.CONTROL.link]
        self.assertTrue(sent)


if __name__ == "__main__":
    unittest.main()
