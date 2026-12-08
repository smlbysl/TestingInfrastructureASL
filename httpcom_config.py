"""HttpCom config of the project: one file for the interface settings, the bench gives them to the HttpCom adapter.

Two parts:
    CONFIGS    settings of the project, the same on every station (buffer, message size, ...)
    STATIONS   what differs per station: address of HttpCom and per-channel changes to CONFIGS

    httpcom = RealHttpComAdapter(wrapper, channels=MyChannels, configs=httpcom_config.configs("lab1"))

Field names are the HttpCom keys (see asl_testing/adapter/httpcom/protocols.py). Ethernet keys are from the HttpCom
config; Rs422Config and Mil1553Config keys are placeholders until the HttpCom API is known. Values below are
examples.

HttpCom itself sits next to asl_testing in the repo and keeps its INI in its own folders (HTTPCOM_INI). Later the
INI can be generated from this file into that path (one source for both); until then HTTPCOM_INI only says
where it is.
"""

__author__ = "İsmail Baysal"

from dataclasses import replace
from pathlib import Path

from asl_testing import EthernetConfig, Rs422Config
from projects.example_project.channels import MyChannels

ROOT = Path(__file__).resolve().parent
HTTPCOM_INI = ROOT / "HttpCom" / "config" / "httpcom.ini"     # placeholder: the INI inside the HttpCom folders

# ---------------------------------------------------------------- project: same on every station

CONFIGS = {
    MyChannels.CONTROL: Rs422Config(baudRate=460800, buffersize=500),
    MyChannels.DIAG: EthernetConfig(interfaceType="UDP", maxMessageSize=1024, buffersize=2000, timeoutAsMs=10),
    MyChannels.SER2: Rs422Config(baudRate=115200),
    # overwriteEnabled stays False: with True a full buffer loses packets without an overflow
}

# ---------------------------------------------------------------- stations: what differs per bench

STATIONS = {
    "lab1": {
        "host": "192.168.1.10",                 # address of HttpCom (for the HttpClient)
        "port": 8080,
        "changes": {                            # channel -> changed keys of CONFIGS
            MyChannels.DIAG: {"maxMessageSize": 1500},
        },
    },
}


def configs(station: str) -> dict:
    """CONFIGS with the changes of the station: channel -> config, for HttpComAdapter(configs=...)."""
    changes = STATIONS[station].get("changes", {})
    return {channel: replace(config, **changes.get(channel, {})) for channel, config in CONFIGS.items()}
