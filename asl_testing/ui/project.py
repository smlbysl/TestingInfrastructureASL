"""What asl-ui reads from a test project: settings, station files, tests, source files.

No fixed folder layout is needed. The project root is the folder of the nearest pyproject.toml or pytest.ini
(as for pytest). From there:

    [tool.asl] of pyproject.toml    project, channels, bench, station (default), stations (folder)
    stations/<name>.toml            the station files ([tool.asl] stations or ASL_STATIONS: another folder)
    asl_results (pytest ini)        the results folder (default: results)

Station files are only read here (TOML); project code is never imported into the server. Everything that
imports project code (collecting tests, asl-station status / check / apply) runs in a separate Python process,
so a change in the project is seen at the next call and a broken module cannot stop the server.
"""

__author__ = "İsmail Baysal"

import configparser
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from asl_testing.bench_info import _public
from asl_testing.station.errors import StationError
from asl_testing.station.file import (LINKS, Station, find_root, read_toml, stations_folder, tool_settings)


class Project:
    def __init__(self, root: Optional[Path] = None, results: Optional[str] = None, python: str = sys.executable):
        self.root = find_root(root)
        self.python = python
        self._results = results

    # ---------------------------------------------------------------- settings

    @property
    def settings(self) -> dict:
        return tool_settings(self.root)

    def pytest_ini(self) -> dict:
        """[pytest] of pytest.ini, or [tool.pytest.ini_options] of pyproject.toml."""
        ini = self.root / "pytest.ini"
        if ini.is_file():
            parser = configparser.ConfigParser()
            parser.read(ini, encoding="utf-8")
            return dict(parser["pytest"]) if parser.has_section("pytest") else {}
        py = self.root / "pyproject.toml"
        if py.is_file():
            return read_toml(py).get("tool", {}).get("pytest", {}).get("ini_options", {})
        return {}

    @property
    def results(self) -> Path:
        """--results of asl-ui, else asl_results of the pytest ini, else results (relative to the root)."""
        name = self._results or self.pytest_ini().get("asl_results") or "results"
        path = Path(str(name).strip())
        return path if path.is_absolute() else self.root / path

    @property
    def stations_dir(self) -> Path:
        return stations_folder(self.root)

    def info(self) -> dict:
        s = self.settings
        return {
            "root": str(self.root),
            "name": self.root.name,
            "tool_asl": s,
            "default_station": s.get("station") or "",
            "stations_dir": str(self.stations_dir),
            "results": str(self.results),
            "pytest_ini": {k: v for k, v in self.pytest_ini().items() if k in ("addopts", "testpaths", "asl_results",
                                                                            "asl_benches", "asl_phases")},
            "python": self.python,
        }

    # ---------------------------------------------------------------- stations

    def station_names(self) -> list[str]:
        folder = self.stations_dir
        if not folder.is_dir():
            return []
        return sorted(p.stem for p in folder.glob("*.toml") if p.stem != "local")

    def station(self, name: str) -> dict:
        """A station file as the interface shows it: lines, power, httpcom, defaults; secrets as ***.
        local.toml of the folder is laid over it (as for a run); "local" lists what it changes."""
        if name not in self.station_names():
            raise StationError(f"no station {name!r} (stations: {', '.join(self.station_names()) or 'none'})")
        out = {"name": name, "file": str(self.stations_dir / f"{name}.toml")}
        local = self.stations_dir / "local.toml"
        out["local"] = sorted(read_toml(local)) if local.is_file() else []
        try:
            st = Station.load(name, self.stations_dir, self.root)
        except StationError as error:
            return {**out, "error": str(error), "lines": {}}
        out.update({
            "project": st.data.get("project", ""),
            "channels": st.data.get("channels", ""),
            "bench": st.data.get("bench", ""),
            "variant": st.data.get("variant", ""),
            "signals": st.data.get("signals", ""),
            "lines": {key: _public(_flat(value)) for key, value in st.lines.items()},
            "httpcom": _public(_flat(st.httpcom)),
            "power": _public(_flat(st.power or {})),
            "manual": st.manual or None,
        })
        return out

    def stations(self) -> list[dict]:
        return [self.station(n) for n in self.station_names()]

    def station_tool(self, command: str, name: str, timeout: float = 120) -> dict:
        """asl-station status / check / apply in a separate process: its lines and exit code."""
        if command not in ("status", "check", "apply"):
            raise ValueError(command)
        if name not in self.station_names():
            raise StationError(f"no station {name!r}")
        done = self._python(["-m", "asl_testing.station", command, name], timeout)
        items = []
        for line in done.stdout.splitlines():
            if line.startswith(("OK  ", "DIFF")):
                ok = line.startswith("OK")
                what, _, detail = line[4:].strip().partition(": ")
                items.append({"what": what, "ok": ok, "detail": detail})
        return {"command": command, "station": name, "code": done.returncode, "items": items,
                "output": done.stdout[-8000:], "error": done.stderr[-4000:]}

    # ---------------------------------------------------------------- tests

    def tests(self, timeout: float = 120) -> dict:
        """pytest --collect-only in a separate process (no bench is opened, no results folder)."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "tests.json"
            done = self._python(["-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                                 "-p", "asl_testing.ui.collect", "--no-asl-report"], timeout, ASL_UI_COLLECT=str(out))
            tests = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else []
        return {"tests": tests, "code": done.returncode,
                "error": "" if tests or done.returncode == 0 else (done.stdout + done.stderr)[-4000:]}

    def source(self, rel: str) -> str:
        """A text file of the project (a test file for the code view); only under the root."""
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise FileNotFoundError(rel)
        if path.stat().st_size > 2_000_000:
            raise ValueError(f"{rel}: too large")
        return path.read_text(encoding="utf-8", errors="replace")

    # ---------------------------------------------------------------- helpers

    def _python(self, args: list[str], timeout: float, **env) -> subprocess.CompletedProcess:
        environ = {**os.environ, **env, "PYTHONIOENCODING": "utf-8"}
        here = str(Path(__file__).resolve().parents[2])        # asl_testing importable without pip install
        environ["PYTHONPATH"] = os.pathsep.join(p for p in (here, environ.get("PYTHONPATH", "")) if p)
        return subprocess.run([self.python, *args], cwd=self.root, env=environ, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)


def _flat(settings: dict) -> dict:
    """Nested tables of a setting as text (config = {...}), so the table of the interface stays flat."""
    return {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in settings.items()}


__all__ = ["Project", "LINKS"]
