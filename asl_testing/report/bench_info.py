"""What a bench is made of, for the report (report.json run.bench_info, the Ortam tab of report.html).

    describe(bench)     class, station file, variant, projects, channels with their adapter and line, adapters,
                        power, DUT, nodes, operator, rules; secrets of the station file are left out (***)
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.set import AdapterSet
from asl_testing.bench.power import PsuPower


def describe(bench) -> dict:
    def kind(obj) -> str:
        return type(obj).__name__ if obj is not None else ""

    out = {"class": f"{type(bench).__module__}.{type(bench).__qualname__}", "name": bench.name}
    if bench.variant:
        out["variant"] = bench.variant
    if bench._interface is not None:
        out["signals"] = getattr(bench._interface, "name", "") or kind(bench._interface)
    if bench.station is not None:
        out["station"] = {"name": bench.station.name, **({"file": str(bench.station.path)} if bench.station.path
                                                          else {})}
    out["projects"] = [p.__name__ for p in bench.projects]
    adapter = bench.comm.adapter if bench.comm is not None else None
    channels = []
    for ch in bench.project_channels():
        entry = {"name": ch.name or str(ch), "interface": ch.key, "link": str(ch.link) if ch.link else ""}
        if isinstance(adapter, AdapterSet):
            try:
                entry["adapter"] = adapter.name_of(ch)
            except Exception:                           # a channel no adapter carries
                entry["adapter"] = ""
        elif bench.adapters_by_name:
            entry["adapter"] = next(iter(bench.adapters_by_name))
        if bench.station is not None and ch.key in getattr(bench.station, "lines", {}):
            entry["line"] = _public(bench.station.lines[ch.key])
        channels.append(entry)
    out["channels"] = channels
    out["adapters"] = {name: kind(a) for name, a in bench.adapters_by_name.items()}
    if bench.power is not None:
        power = {"type": kind(bench.power)}
        if isinstance(bench.power, PsuPower):
            power["psu"] = kind(bench.power.psu)
            if bench.power.outputs:
                power["outputs"] = list(bench.power.outputs)
        if bench.station is not None and bench.station.power:
            power["settings"] = _public({k: v for k, v in bench.station.power.items() if not isinstance(v, dict)})
        out["power"] = power
    if bench.dut is not None:
        out["dut"] = {"type": kind(bench.dut)}
    out["nodes"] = {name: kind(node) for name, node in bench._nodes.items()}
    if bench.manual is not None:
        out["manual"] = kind(bench.manual)
    if bench.rules is not None:
        out["rules"] = [r.name for r in bench.rules.defaults]
    return out


_SECRET = ("password", "passwd", "token", "secret", "api_key")


def _public(settings: dict) -> dict:
    """Settings without secrets (report)."""
    return {k: ("***" if any(w in str(k).lower() for w in _SECRET) else v) for k, v in settings.items()}
