"""The variants of a project as the interface shows them (the Variant field, the tests that will be skipped).

`python -m asl_testing.ui.variantinfo --root PROJECT` (run by asl-ui in a process of its own) reads
{"has": ["status.serial", ...]}, the signals the @variant(has=...) marks of the tests ask for, from stdin and prints JSON:

    {"spec": "lib.project.variants:VARIANTS", "error": "",
     "variants": [{"name": "A", "channels": ["rs422.p1"], "has": {"status.serial": true}, "error": ""}, ...]}

variants is [] without [tool.asl] variants. The messages of a variant are made as in Bench.open, but nothing is opened;
a variant whose messages cannot be made has its error, the others are shown all the same. has: null = not known.
"""

__author__ = "İsmail Baysal"

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace


def made_signals(chosen, name: str, projects: list, table: dict):
    """The Signals of a variant with its messages made, on a stand-in for the bench; close() it afterwards."""
    from asl_testing.bench.variants import Values
    cls = chosen.signals_class()
    if cls is None:
        return None
    bench = SimpleNamespace(variant=name, variants=table, values=Values(chosen.values, f"variant {name}"),
                            comm=SimpleNamespace(projects=projects))
    signals = cls(bench, name)
    try:
        signals.make()
    except BaseException:
        signals.close()
        raise
    return signals


def has_signal(signals, path: str):
    """True / False, None for a name no variant has."""
    try:
        return signals is not None and signals.has(path)
    except ValueError:                              # a wrong name: the test is an error, not skipped
        return None


def describe(name: str, table: dict, projects: list, paths: list) -> dict:
    from asl_testing.bench.variants import select_variant
    out = {"name": name, "channels": [], "has": {}, "error": ""}
    try:
        signals = made_signals(select_variant(name, table), name, projects, table)
    except Exception as error:                      # noqa: BLE001 - project code may fail in any way
        return {**out, "has": {p: None for p in paths}, "error": f"{type(error).__name__}: {error}"}
    out["has"] = {p: has_signal(signals, p) for p in paths}
    if signals is not None:
        out["channels"] = signals.channels()
        signals.close()
    return out


def run(root: Path, paths: list) -> dict:
    from asl_testing.ui.project import tool_settings
    from asl_testing.ui.validate import _import
    settings = tool_settings(root)
    spec = settings.get("variants") or ""
    out = {"spec": spec, "error": "", "variants": []}
    if not spec:
        return out
    sys.path[:0] = [str(root)]
    try:
        table = _import(spec)
        projects = [_import(p) for p in settings.get("projects") or []]
        names = list(table)
    except Exception as error:                      # noqa: BLE001
        return {**out, "error": f"[tool.asl] variants = {spec!r}: {type(error).__name__}: {error}"}
    return {**out, "variants": [describe(n, table, projects, paths) for n in names]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="asl_testing.ui.variantinfo")
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    request = json.loads(sys.stdin.read() or "{}")
    result = run(Path(args.root), list(request.get("has") or []))
    sys.stdout.write("\n" + json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
