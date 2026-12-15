"""Settings of a test run: one place instead of command line options and environment variables.

    # pyproject.toml of the project: defaults of every run
    [tool.asl]
    project  = "dev.messages:DevMessage"     # message base (module:Class); also channels, bench, signals, variant
    station  = "sim"                         # the station when none is selected
    benches  = ["dev.benches"]               # modules of Bench classes selected by name (pytest --station=classic)
    stations = "stations"                    # folder of the station files (default: <root>/stations)
    phases   = ["powerup", "operational", "malfunction"]   # order of pytest.mark.phase
    strict   = false                         # rules of the test standard (asl_testing.testing.strict)
    requirements = "export.csv"              # requirement export (id, revision): impact, strict check
    station_check = true                     # bench open: stop if the station is not ready (asl station check)
    station_apply = false                    # bench open: set up what is missing (asl station apply), then go
    hardware = false                         # run the hardware tests (pytest.mark.hardware, HardwareTestCase)
    timeout  = 1.0                           # default wait of the expect_* helpers (s)

    [tool.asl.report]
    folder = "results"                       # results/<run>/
    files  = ["json", "html", "traffic", "live"]   # [] = no report; json is needed by the others

    # stations/<name>.toml can give the run keys again for that station (they win over [tool.asl]):
    station_check = false                    # e.g. a station that is set up by hand
    hardware = true                          # the hardware tests run on this station
    [report]
    files = ["json", "html"]

The only selection left on the command line: pytest --station=<name> (unittest: ASL_STATION=<name>); the name
is a station file (stations/<name>.toml or a path) or the name of a Bench class of [tool.asl] benches.
pytest --phase and -k still select tests.
"""

__author__ = "İsmail Baysal"

import os
from pathlib import Path
from typing import Optional

PHASES = ["powerup", "operational", "malfunction"]
REPORT_FILES = ("json", "html", "traffic", "live")
DEFAULTS = {"station": None, "benches": [], "stations": None, "phases": PHASES, "strict": False,
            "requirements": None, "station_check": True, "station_apply": False, "hardware": False, "timeout": 1.0,
            "report": {"folder": "results", "files": list(REPORT_FILES)}}
RUN_KEYS = ("station_check", "station_apply", "strict", "requirements", "hardware", "report")    # a station file may give these again
TOOL_KEYS = {"project", "channels", "bench", "signals", "variant", *DEFAULTS}

REMOVED_ENV = {
    "ASL_BENCH": "ASL_STATION=<name> (a station file or a bench name)",
    "ASL_BENCHES": "[tool.asl] benches = [...] in pyproject.toml",
    "ASL_STATIONS": "[tool.asl] stations = \"...\" in pyproject.toml",
    "ASL_STATION_CHECK": "station_check = false in the station file (or [tool.asl])",
    "ASL_RESULTS": "[tool.asl.report] folder = \"...\" in pyproject.toml",
    "ASL_HARDWARE": "hardware = true in the station file (or [tool.asl])",
    "ASL_TIMEOUT": "[tool.asl] timeout = ... in pyproject.toml",
}
REMOVED_OPTIONS = {
    "--bench": "--station=<name> (a station file or a bench name)",
    "--stations-dir": "[tool.asl] stations = \"...\"",
    "--no-station-check": "station_check = false in the station file (or [tool.asl])",
    "--asl-results": "[tool.asl.report] folder = \"...\"",
    "--no-asl-report": "[tool.asl.report] files = []",
    "--no-asl-html": "[tool.asl.report] files without \"html\"",
    "--no-asl-traffic": "[tool.asl.report] files without \"traffic\"",
    "--no-asl-live": "[tool.asl.report] files without \"live\"",
    "--asl-strict": "strict = true in [tool.asl] (or the station file)",
    "--asl-requirements": "requirements = \"export.csv\" in [tool.asl] (or the station file)",
}
REMOVED_INI = {
    "asl_benches": "[tool.asl] benches", "asl_results": "[tool.asl.report] folder",
    "asl_phases": "[tool.asl] phases", "asl_strict": "[tool.asl] strict",
}


class SettingsError(ValueError):
    """A removed option / environment variable is used, or a setting is wrong."""


def removed_environment() -> list[str]:
    """Removed ASL_* variables that are set, each with what replaces it."""
    return [f"{name} is no longer read: use {instead}" for name, instead in REMOVED_ENV.items() if os.environ.get(name)]


def check_environment() -> None:
    """Stops a run that sets a removed variable (it would silently select something else)."""
    problems = removed_environment()
    if problems:
        raise SettingsError("asl_testing settings:\n  " + "\n  ".join(problems) +
                            "\n  (docs/local-ai/kullanim/15_ayarlar.md)")


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for key, value in over.items():
        out[key] = {**out[key], **value} if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def project_settings(root: Optional[Path] = None) -> dict:
    """DEFAULTS with [tool.asl] of the project's pyproject.toml over them."""
    from asl_testing.station.file import find_root, tool_settings
    tool = tool_settings(root or find_root())
    unknown = sorted(set(tool) - TOOL_KEYS)
    if unknown:
        raise SettingsError(f"[tool.asl]: unknown key(s) {', '.join(unknown)} (keys: {', '.join(sorted(TOOL_KEYS))})")
    found = _merge(DEFAULTS, tool)
    _check_report(found["report"], "[tool.asl.report]")
    return found


def run_settings(station=None, root: Optional[Path] = None) -> dict:
    """project_settings() with the run keys of the station file (RUN_KEYS) over them. station: a Station, a
    name / path of a station file, or None (a bench name that is no station file is None too)."""
    found = project_settings(root)
    data = {}
    if station is not None:
        from asl_testing.station.file import Station
        if not isinstance(station, Station):
            station = station_file(station, root)
        data = station.data if station is not None else {}
    over = {k: data[k] for k in RUN_KEYS if k in data}
    found = _merge(found, over)
    _check_report(found["report"], "[report] of the station file")
    return found


def is_station_file(name, root: Optional[Path] = None) -> bool:
    """True if name is a station file: a path ("x.toml", "a/b") or <stations>/<name>.toml exists. Otherwise the
    name may be a bench name ([tool.asl] benches)."""
    from asl_testing.station.file import find_root, stations_folder
    text = str(name)
    if text.endswith(".toml") or "/" in text or os.sep in text:
        return True
    return (stations_folder(root or find_root()) / f"{text}.toml").is_file()


def station_file(name, root: Optional[Path] = None):
    """The Station of a name if it is a station file, else None (then it may be a bench name)."""
    from asl_testing.station.file import Station
    return Station.load(str(name), root=root) if is_station_file(name, root) else None


def _check_report(report: dict, where: str) -> None:
    files = report.get("files", [])
    bad = [f for f in files if f not in REPORT_FILES]
    if bad or not isinstance(files, list):
        raise SettingsError(f"{where} files: {bad or files!r}; choose from {list(REPORT_FILES)}")
    unknown = set(report) - {"folder", "files"}
    if unknown:
        raise SettingsError(f"{where}: unknown key(s) {', '.join(sorted(unknown))} (folder, files)")
    if files and "json" not in files:
        raise SettingsError(f"{where} files: {files}: \"json\" is needed by the others (or files = [] for no report)")


def report_files(settings: dict) -> set:
    return set(settings["report"]["files"])
