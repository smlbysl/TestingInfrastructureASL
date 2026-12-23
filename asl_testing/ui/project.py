"""What asl-ui reads from a test project: settings, station files, tests, source files.

No fixed folder layout is needed. The project root is the folder of the nearest pyproject.toml or pytest.ini
(as for pytest). The interface finds the rest in [tool.asl] of pyproject.toml (read only by the interface; the
tests make their Bench in their conftest as before):

    [tool.asl]
    channels = "projects.example_project.channels:MyChannels"     # the ChannelSet of the project
    projects = ["projects.example_project.header:ProjectBase"]    # message families (Bench(..., projects))
    stations = "stations"                                         # folder of the station files (default)
    logs     = "logs/runs"                                        # Bench(log_dir=...): one folder per run (default)
    variants = "lib.project.variants:VARIANTS"                    # Bench(variants=...), a device with variants only
    station  = "sim"                                              # station selected first (optional)

Station files are only read here (TOML); project code is never imported into the server. Everything that
imports project code (collecting tests, checking a station) runs in a separate Python process, so a change in
the project is seen at the next call and a broken module cannot stop the server.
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

SECRET_WORDS = ("password", "passwd", "token", "secret", "apikey", "api_key")


class StationError(ValueError):
    """A station file that cannot be read."""


def find_root(start: Optional[Path] = None) -> Path:
    """Folder of the nearest pyproject.toml or pytest.ini, upwards from start (default: current folder)."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "pyproject.toml").is_file() or (folder / "pytest.ini").is_file():
            return folder
    return here


def read_toml(path: Path) -> dict:
    try:
        import tomllib
    except ImportError:                                     # Python 3.10
        import tomli as tomllib
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as error:
        raise StationError(f"{path}: {error}") from None


def tool_settings(root: Path) -> dict:
    """[tool.asl] of the project's pyproject.toml ({} without one)."""
    path = root / "pyproject.toml"
    return read_toml(path).get("tool", {}).get("asl", {}) if path.is_file() else {}


def public(settings: dict) -> dict:
    """Settings with secret values (password, token ...) as ***."""
    return {k: ("***" if any(w in str(k).lower() for w in SECRET_WORDS) else v) for k, v in settings.items()}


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
            parser = configparser.ConfigParser(interpolation=None)
            parser.read(ini, encoding="utf-8")
            return dict(parser["pytest"]) if parser.has_section("pytest") else {}
        py = self.root / "pyproject.toml"
        if py.is_file():
            return read_toml(py).get("tool", {}).get("pytest", {}).get("ini_options", {})
        return {}

    def _path(self, value, default: str) -> Path:
        path = Path(str(value or default).strip())
        return path if path.is_absolute() else self.root / path

    @property
    def results(self) -> Path:
        """The run folders: --results of asl-ui, else [tool.asl] logs, else logs/runs (Bench(log_dir=...))."""
        return self._path(self._results or self.settings.get("logs"), "logs/runs")

    @property
    def stations_dir(self) -> Path:
        if os.environ.get("ASL_STATIONS"):
            return Path(os.environ["ASL_STATIONS"])
        return self._path(self.settings.get("stations"), "stations")

    def info(self) -> dict:
        s = self.settings
        return {
            "root": str(self.root),
            "name": self.root.name,
            "tool_asl": s,
            "default_station": s.get("station") or "",
            "stations_dir": str(self.stations_dir),
            "results": str(self.results),
            "configured": bool(s.get("channels")),
            "pytest_ini": {k: v for k, v in self.pytest_ini().items() if k in ("addopts", "testpaths")},
            "python": self.python,
        }

    # ---------------------------------------------------------------- stations

    def station_names(self) -> list[str]:
        folder = self.stations_dir
        if not folder.is_dir():
            return []
        return sorted(p.stem for p in folder.glob("*.toml") if p.stem != "local")

    def station(self, name: str) -> dict:
        """A station file as the interface shows it: lines, sections of the vias, power, nodes, dut; secrets as ***."""
        if name not in self.station_names():
            raise StationError(f"no station {name!r} (stations: {', '.join(self.station_names()) or 'none'})")
        path = self.stations_dir / f"{name}.toml"
        out = {"name": name, "file": str(path), "lines": {}, "sections": {}, "power": {}, "nodes": {}, "dut": "",
               "variant": ""}
        try:
            data = read_toml(path)
        except StationError as error:
            return {**out, "error": str(error)}
        lines = data.get("interfaces") or {}
        out["lines"] = {str(k): public(_flat(v)) for k, v in lines.items() if isinstance(v, dict)}
        out["sections"] = {k: public(_flat(v)) for k, v in data.items()
                           if isinstance(v, dict) and k not in ("interfaces", "power", "nodes", "dut")}
        power = dict(data.get("power") or {})
        outputs = power.pop("output", {}) or {}
        out["power"] = public(_flat(power))
        out["power_outputs"] = {str(k): v for k, v in outputs.items()} if isinstance(outputs, dict) else {}
        out["nodes"] = {k: v for k, v in (data.get("nodes") or {}).items() if isinstance(v, str)}
        dut = data.get("dut")
        out["variant"] = data["variant"] if isinstance(data.get("variant"), str) else ""
        out["dut"] = dut.get("class", "") if isinstance(dut, dict) else ""
        return out

    def stations(self) -> list[dict]:
        return [self.station(n) for n in self.station_names()]

    # ---------------------------------------------------------------- tests

    def tests(self, timeout: float = 120) -> dict:
        """pytest --collect-only in a separate process (nothing runs, no bench is opened)."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "tests.json"
            done = self._python(["-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                                 "-p", "asl_testing.ui.collect"], timeout, ASL_UI_COLLECT=str(out))
            data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        tests = data.get("tests", []) if isinstance(data, dict) else data
        return {"tests": tests, "conditions": data.get("conditions", {}) if isinstance(data, dict) else {},
                "code": done.returncode,
                "error": "" if tests or done.returncode == 0 else (done.stdout + done.stderr)[-4000:]}

    def variants(self, tests: list) -> dict:
        """The variants of the project (asl_testing.ui.variantinfo); every test with @variant gets "runs_on", the names
        of the variants it runs on."""
        paths = sorted({m["has"] for t in tests for m in t.get("variant") or [] if m["has"]})
        found = self._json_tool("asl_testing.ui.variantinfo", [], {"has": paths})
        for t in tests:
            if t.get("variant") and found["variants"]:
                t["runs_on"] = [v["name"] for v in found["variants"]
                                if all((not m["names"] or v["name"] in m["names"])
                                       and (not m["has"] or v["has"].get(m["has"]) is not False) for m in t["variant"])]
        return found

    def rules(self, tests: list = (), timeout: float = 60) -> dict:
        """The default rules, the project's common rules ([tool.asl] rules) and those of the variants in a separate
        process; tests: the collected ones, the signals their @rules name are looked for in every variant."""
        signals = sorted({r["signal"] for t in tests for r in t.get("rule_info") or [] if r.get("signal")})
        done = self._python(["-m", "asl_testing.ui.ruleinfo", str(self.root)], timeout,
                            stdin=json.dumps({"signals": signals}))
        try:
            return json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"defaults": [], "common": [], "variants": {}, "spec": "", "error": (done.stderr or done.stdout)[-2000:]}

    def messages(self, timeout: float = 60) -> dict:
        """Message classes and objects of the project (asl_testing.ui.messages_probe) and, in "missing", the modules
        that define messages or make message objects but that no [tool.asl] setting reaches."""
        from asl_testing.ui import scaffold                  # noqa: PLC0415
        done = self._python(["-m", "asl_testing.ui.messages_probe", "--root", str(self.root)], timeout)
        try:
            out = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            out = {"classes": [], "objects": [], "module_errors": {}, "searched": [], "imported": [],
                   "error": (done.stderr or done.stdout)[-2000:] or "messages_probe failed"}
        imported = set(out.get("imported") or [])
        cand = scaffold.candidates(self.root)
        found = cand.get("messages", [])
        names = {c["name"] for c in out.get("classes") or []} | set(cand.get("classes", []))
        found += [m for m in scaffold.object_modules(self.root, names) if m not in found]
        # only modules of this project's messages: they import the header module or a module that has its messages
        known = {str(spec).partition(":")[0] for spec in self.settings.get("projects") or []}
        known |= {c["module"] for c in out.get("classes") or []}
        texts = {}
        for m in found:
            try:
                texts[m] = (self.root / (m.replace(".", "/") + ".py")).read_text(encoding="utf-8", errors="replace")
            except OSError:
                try:
                    texts[m] = (self.root / m.replace(".", "/") / "__init__.py").read_text(encoding="utf-8", errors="replace")
                except OSError:
                    texts[m] = ""
        mine, grew = set(), True
        while grew:
            grew = False
            for m in found:
                if m not in mine and any(k in texts[m] for k in known | mine):
                    mine.add(m)
                    grew = True
        out["missing"] = [m for m in found if m in mine and m not in imported and m not in (out.get("module_errors") or {})]
        return out

    def source(self, rel: str) -> str:
        """A text file of the project (a test file for the code view); only under the root."""
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise FileNotFoundError(rel)
        if path.stat().st_size > 2_000_000:
            raise ValueError(f"{rel}: too large")
        return path.read_text(encoding="utf-8", errors="replace")

    # ---------------------------------------------------------------- helpers

    def decode(self, rows: list) -> list:
        """Fields of traffic rows ({message, data}) by the project's message classes (asl_testing.ui.decode)."""
        return self._json_tool("asl_testing.ui.decode", [], rows)

    def uts_service(self, station: str, op: str, via: str = "httpcom") -> dict:
        """The HttpCom service of a station by hand (asl_testing.ui.uts_service): status, start or stop."""
        return self._json_tool("asl_testing.ui.uts_service", ["--station", station, op, "--via", via], {})

    def describe_vias(self, classes: list) -> dict:
        """What the station editor shows of adapter classes ("module:Class"), imported in a separate process."""
        return self._json_tool("asl_testing.ui.adapter_new", [], {"classes": [str(c) for c in classes][:20]})

    def measure(self, run_dir: Path, signals: list, points: int = 300) -> dict:
        """Signals of a run's traffic.csv on one time grid (asl_testing.ui.measure)."""
        return self._json_tool("asl_testing.ui.measure", ["--run", str(run_dir)], {"signals": signals, "points": points})

    def make_report(self, run_dir: Path) -> dict:
        """asl-report for one run: report.html, doors/*.csv and (with python-docx) test_report.docx in its folder."""
        if not (run_dir / "results.jsonl").is_file():
            raise ValueError("this run has no results.jsonl (made before the report records, or no test ended)")
        proc = subprocess.run([self.python, "-m", "asl_testing.report", str(run_dir), "--root", str(self.root)],
                              cwd=self.root, env=self.env(), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=300)
        files = [Path(line).name for line in proc.stdout.splitlines() if line.strip()]
        return {"code": proc.returncode, "files": files, "report": (run_dir / "report.html").is_file(),
                "notes": [line for line in proc.stderr.splitlines() if line.strip()][-20:]}

    def doc(self, name: str) -> Path:
        """An HTML guide (docs/kilavuz/<name>.html) of the project, else of the asl_testing checkout."""
        if not name.replace("_", "").isalnum():
            raise FileNotFoundError(name)
        for base in (self.root, Path(__file__).resolve().parents[2]):
            file = base / "docs" / "kilavuz" / f"{name}.html"
            if file.is_file():
                return file
        raise FileNotFoundError(f"docs/kilavuz/{name}.html (not in the project nor in the asl_testing checkout)")

    def _json_tool(self, module: str, args: list, request) -> object:
        proc = subprocess.run([self.python, "-m", module, "--root", str(self.root), *args], cwd=self.root,
                              env=self.env(), input=json.dumps(request), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        try:
            return json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise ValueError(f"{module.rsplit('.', 1)[-1]} failed: {(proc.stderr or proc.stdout)[-500:]}") from None

    def env(self, **extra) -> dict:
        environ = {**os.environ, **extra, "PYTHONIOENCODING": "utf-8"}
        paths = [str(Path(__file__).resolve().parents[2]), str(self.root), environ.get("PYTHONPATH", "")]
        environ["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(p for p in paths if p))
        return environ

    def _python(self, args: list[str], timeout: float, stdin: str = "", **env) -> subprocess.CompletedProcess:
        return subprocess.run([self.python, *args], cwd=self.root, env=self.env(**env), input=stdin,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _flat(settings: dict) -> dict:
    """Nested tables of a setting as text (config = {...}), so the table of the interface stays flat."""
    return {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in settings.items()}


__all__ = ["Project", "StationError", "find_root", "read_toml", "tool_settings"]
