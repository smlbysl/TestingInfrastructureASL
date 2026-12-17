"""Smallest bench: the station file says what carries each channel; the bench builds Comm on it.

Run from the repository root:   python -m examples.bench_example

stations/sim.toml puts every channel on the fake UTS, so this runs without a device: the "device" is played by
injecting its packets into the fake. On a real desk only the station file changes (stations/lab1.toml).
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench, Direction
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002


def main() -> None:
    with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
        status = comut(DEST, SRC, 0x20)                        # RX: what the device sends on CONTROL
        status.has_new()

        bench.comm.send(comut(SRC, DEST, 0x23, direction=Direction.TX))     # 0x21 would be answered by the node of sim.toml
        uts = bench.adapters.adapter_of(MyChannels.CONTROL)
        print("sent on", MyChannels.CONTROL, "->", uts.posted[-1][:2])

        device = MyChannels.CONTROL
        uts.inject(device, comut(DEST, SRC, 0x20, direction=Direction.TX).pack())   # the device answers
        print("received:", bench.comm.wait_new(status, timeout=1.0), "packet(s) of", type(status).__name__)


if __name__ == "__main__":
    main()
