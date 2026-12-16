"""End-to-end example with a fake UTS.

Shows: periodic and one-shot TX, RX dispatch, listeners, unknown / invalid packets,
channels sharing an interface (envelope), line-level events, RX timeout and recovery,
a re-created message replacing the old one, UTS errors and the logs.

Run from the repository root:  python -m examples.example
"""

__author__ = "İsmail Baysal"

import ctypes
import logging
import time

from asl_testing import Comm, FakeUtsAdapter, WireReceived, WireSent, Direction, Timing, CommLogger, ErrorLog
from projects.example_project.channels import MyChannels
from projects.example_project.lines import UTS_LINES
from projects.example_project.messages import bambaşka, comut, diag_log, motor_cmd, request, ser_cmd, ser_report
from projects.example_project.header import ProjectBase

SRC, DEST = 0x0001, 0x0002


def device_sends(adapter: FakeUtsAdapter, msg) -> None:
    """Plays the device: the packet, with the channel's envelope, appears in the UTS receive buffer."""
    ch = msg.channel
    adapter.inject(ch, ch.framing.envelope.on_send(msg.pack()))


def main() -> None:
    # General log: every layer (and the test code) in one file; set once by the test side
    logging.basicConfig(filename="comm.log", filemode="w", level=logging.DEBUG,
                        format="%(asctime)s %(levelname)-7s %(name)-28s %(message)s")
    adapter = FakeUtsAdapter(UTS_LINES)
    comm = Comm(adapter, [ProjectBase], poll_interval=0.01)
    history = CommLogger(comm, "comm_history.csv")
    errors = ErrorLog(comm, "comm_errors.log")

    # --- Message objects (from the ICD) --------------------------------------
    sw_req = request(SRC, DEST, 0x10, direction=Direction.TX, tx=Timing(0.02))
    status = comut(DEST, SRC, 0x20, rx=Timing(0.05, tolerance=1.5))
    diag = bambaşka(0x07, SRC, 0x40)                                    # Family2 -> DIAG (Ethernet + header)

    seen = []
    comm.on_receive(status, lambda ev: seen.append(hex(ev.snapshot().comut[0])))
    wire_rx, wire_tx = [], []
    comm.subscribe(WireReceived, lambda ev: wire_rx.append((str(ev.channel), ev.wire)))
    comm.subscribe(WireSent, lambda ev: wire_tx.append((str(ev.channel), ev.wire)))

    comm.open()

    # --- TX ---------------------------------------------------------------------
    print("TX")
    comm.start(sw_req)
    time.sleep(0.1)
    comm.stop(sw_req)
    periodic = len(adapter.posted)
    comm.send(sw_req)
    print(f"  periodic sends: {periodic}, after one-shot: {len(adapter.posted)}, "
          f"counter: {sw_req.messageCounter.val}")

    # --- RX ---------------------------------------------------------------------
    print("\nRX")
    remote = comut(DEST, SRC, 0x20, direction=Direction.TX)          # the device's copy of the message
    for value in (0xCAFE, 0xBEEF):
        remote.comut[0] = value
        device_sends(adapter, remote)
        time.sleep(0.03)

    remote_diag = bambaşka(0x07, SRC, 0x40, direction=Direction.TX)
    remote_diag.request[0] = 0x1234
    device_sends(adapter, remote_diag)

    bad = bytearray(remote.pack())
    bad[comut.checksum.offset] ^= 0xFF                                   # broken CRC
    adapter.inject(MyChannels.CONTROL, bytes(bad))
    adapter.inject(MyChannels.CONTROL, bytes(16))                            # matches no message
    adapter.inject(MyChannels.DIAG, b"\x01\x02\x03")                          # no header: DIAG rejects it
    time.sleep(0.05)

    print(f"  status.comut[0] = 0x{status.comut[0]:X}, uts time = {status.rx_state.timestamp:.3f}")
    print(f"  listener saw: {seen}")
    print(f"  diag.request[0] = 0x{diag.request[0]:X}  (DIAG: header removed)")
    print(f"  status valid={status.rx_state.count} invalid={status.rx_state.errors}, "
          f"unknown frames: {[str(f.channel) for f in comm.unknown]}")
    eth_in = next(w for ch, w in wire_rx if ch == str(MyChannels.DIAG))
    print(f"  WireReceived on DIAG: {eth_in[:8].hex(' ')} | ... ({len(eth_in)} bytes, header included)")

    # --- Variable size: the checksum follows the used entries -----------------------
    print("\nVariable size")
    log = diag_log(DEST, SRC, 0x50)
    remote_log = diag_log(DEST, SRC, 0x50, direction=Direction.TX)
    remote_log.count = 3
    for i in range(3):
        remote_log.entries[i] = 0x100 + i
    device_sends(adapter, remote_log)
    time.sleep(0.05)
    print(f"  wire size {remote_log.messageLength.val} of max {ctypes.sizeof(log)}, "
          f"count={log.count}, entries={[hex(x) for x in log.entries[:4]]}")

    # --- No signature: the channel identifies the message ------------------------
    print("\nIdentified by the channel (SER2, no signature)")
    report = ser_report(DEST, SRC, 0x60)
    remote_report = ser_report(DEST, SRC, 0x60, direction=Direction.TX)
    comm.send(ser_cmd(SRC, DEST, 0x61, command=5))
    for count in (2, 5):                                                 # two sizes on the same channel
        remote_report.count = count
        for i in range(count):
            remote_report.values[i] = 10 * count + i
        report.has_new()
        device_sends(adapter, remote_report)
        comm.wait_new(report, timeout=0.5)
        print(f"  {remote_report.messageLength.val} bytes -> count={report.count}, "
              f"values={list(report.values[:report.count])}")
    bad = bytearray(remote_report.pack())
    bad[-1] ^= 0xFF
    adapter.inject(MyChannels.SER2, bytes(bad))
    time.sleep(0.05)
    print(f"  broken CRC -> invalid (not unknown): errors={report.rx_state.errors}")

    # --- RX timeout and recovery -------------------------------------------------
    print("\nRX timeout")
    time.sleep(0.15)                                                     # > 0.05 * 1.5
    device_sends(adapter, remote)
    time.sleep(0.05)

    # --- Re-creating a message replaces the old object ---------------------------
    print("\nRe-create")
    status2 = comut(DEST, SRC, 0x20, rx=Timing(0.05, tolerance=1.5))     # no conflict error
    remote.comut[0] = 0x5555
    device_sends(adapter, remote)
    time.sleep(0.05)
    print(f"  new object: 0x{status2.comut[0]:X}, old object (no longer updated): 0x{status.comut[0]:X}")

    comm.start(sw_req)
    sw_req2 = request(SRC, DEST, 0x10, direction=Direction.TX, tx=Timing(0.02))   # replaces sw_req
    time.sleep(0.05)
    print(f"  old periodic request still running: {comm.tx.is_running(sw_req)}")

    # --- One-shot request bit (after_send of a field type) ----------------------
    print("\nOne-shot bit")
    motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.02))
    first = len(adapter.posted)
    comm.start(motor)
    time.sleep(0.03)
    motor.cmd.startReq = 1                                               # request a start once
    time.sleep(0.1)
    comm.stop(motor)
    offset = motor_cmd.cmd.offset
    bits = [body["message"][offset] & 1 for _, _, body in adapter.posted[first:]]
    print(f"  startReq in sent packets: {bits}, now: {motor.cmd.startReq}, mode kept: {motor.cmd.mode}")

    # --- UTS control: configuration and filters (direct calls) ------------------
    print("\nUTS control")
    comm.adapter.set_config(status, baudRate=115200)                      # message or channel
    comm.adapter.add_filter(status)                                      # CONTROL, no envelope
    comm.adapter.add_filter(diag)                                        # DIAG, after the 8-byte header
    comm.adapter.add_filter(diag)                                        # second time: no change
    print(f"  config CONTROL: {comm.adapter.get_config(MyChannels.CONTROL)}")
    print(f"  filter CONTROL: {comm.adapter.get_filter(status)}")
    kind, groups = comm.adapter.get_filter(MyChannels.DIAG)
    print(f"  filter DIAG:    {kind}, positions {[p for p, _ in groups[0]]}")
    comm.adapter.remove_filter(diag)
    comm.adapter.clear_filter(MyChannels.CONTROL)
    print(f"  after remove / clear: {comm.adapter.get_filter(diag)[0]}, {comm.adapter.get_filter(status)[0]}")

    # --- UTS error ----------------------------------------------------------------
    def unreachable(*args):
        raise ConnectionError("UTS unreachable")

    adapter.post = unreachable
    print(f"\nUTS error: send returned {comm.send(sw_req2)}")
    motor.cmd.startReq = 1
    comm.send(motor)
    print(f"  startReq after a failed send (kept for the next send): {motor.cmd.startReq}")
    del adapter.post

    comm.close()
    print(f"\nline level: {len(wire_tx)} WireSent, {len(wire_rx)} WireReceived")
    history.close()
    errors.close()

    print("\ncomm_history.csv (first lines)")
    with open("comm_history.csv", encoding="utf-8") as f:
        for line in f.readlines()[:4]:
            print("  " + line.rstrip())
    print("\ncomm_errors.log")
    with open("comm_errors.log", encoding="utf-8") as f:
        for line in f:
            print("  " + line.rstrip())


if __name__ == "__main__":
    main()
