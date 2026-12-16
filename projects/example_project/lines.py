"""Lines of the example project's channels on UTS: one line per channel, the settings the adapter needs.

    FakeUtsAdapter(UTS_LINES)       simulation
    MyUts(UTS_LINES)                the real UTS

Later a station file gives the same table ("rs422.p0" = {protocol = "rs422", interface = 0}).
"""

__author__ = "İsmail Baysal"

from projects.example_project.channels import MyChannels

UTS_LINES = {
    MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
    MyChannels.DIAG: {"protocol": "ethernet", "interface": 1},
    MyChannels.SER2: {"protocol": "rs422", "interface": 2},
}
