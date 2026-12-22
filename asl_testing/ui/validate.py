"""The check of a station file for the interface (a separate process: it imports project code).

    python -m asl_testing.ui.validate --root PROJECT FILE.toml
    -> one JSON line: {"ok": bool, "problems": [...], "channels": [{"name", "attr"}]}

What a Bench does when it is made, without opening anything: Station.load, adapters(channels) (every line a channel
of the ChannelSet, every via buildable with its section), power() ([power] valid), the classes of [nodes] and [dut],
the variant (one of [tool.asl] variants): its messages can be made and every channel they are on has a line.
The ChannelSet is [tool.asl] channels of the project's pyproject.toml.
"""

import argparse
import json
import sys
from pathlib import Path


def _import(spec: str):
    import importlib
    module, _, name = spec.partition(":")
    obj = importlib.import_module(module)
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def run(root: Path, path: Path) -> dict:
    from asl_testing.ui.project import tool_settings
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    problems, channels = [], []
    settings = tool_settings(root)
    chset = None
    spec = settings.get("channels")
    if not spec:
        problems.append('pyproject.toml [tool.asl] channels = "module:ChannelSet" is missing: the channels of the '
                        'project cannot be checked')
    else:
        try:
            chset = _import(spec)
            channels = [{"name": ch.name, "attr": attr} for attr, ch in vars(chset).items()
                        if getattr(ch, "name", None) is not None and type(ch).__name__.endswith("Channel")]
            if not channels:
                channels = [{"name": ch.name, "attr": ""} for ch in chset.all()]
        except Exception as error:                      # noqa: BLE001 - project code may fail in any way
            problems.append(f"[tool.asl] channels = {spec!r}: {type(error).__name__}: {error}")
    try:
        from asl_testing.bench.station import Station
        station = Station.load(path)
    except Exception as error:                          # noqa: BLE001
        return {"ok": False, "problems": problems + [str(error)], "channels": channels}
    steps = [("power", station.power), ("nodes", station.node_classes), ("dut", station.dut_class)]
    def variant():
        from asl_testing.bench.variants import select_variant
        table = _import(settings["variants"]) if settings.get("variants") else None
        chosen = select_variant(station.variant, table, path.name)
        if chosen is not None:
            from asl_testing.ui.variantinfo import made_signals
            chosen.dut_class(), chosen.rule_list()
            signals = made_signals(chosen, station.variant, [_import(p) for p in settings.get("projects") or []], table)
            missing = [c for c in signals.channels() if c not in station.interfaces] if signals is not None else []
            if missing:
                raise ValueError(f'variant "{station.variant}" needs a line in [interfaces] for: {", ".join(missing)}')
    steps.append(("variant", variant))
    if chset is not None:
        steps.insert(0, ("interfaces", lambda: station.adapters(chset)))
    for what, step in steps:
        try:
            step()
        except Exception as error:                      # noqa: BLE001
            problems.append(f"{error}" if what in str(error) else f"[{what}] {error}")
    return {"ok": not problems, "problems": problems, "channels": channels}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="asl_testing.ui.validate")
    parser.add_argument("--root", required=True)
    parser.add_argument("file")
    args = parser.parse_args(argv)
    result = run(Path(args.root), Path(args.file))
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
