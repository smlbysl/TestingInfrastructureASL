"""asl-ui: the web interface of a test project (configuration and monitoring).

    asl-ui                              project of the current folder, http://127.0.0.1:8765
    asl-ui --root ../my_project --open  another project; opens the browser
    asl-ui --host 0.0.0.0 --token XYZ   on a server: other computers connect (the token is required)

Only the Python standard library is used. The page (React, built into asl_testing/ui/static) talks to the API
below; with no server behind it the same page shows demo data.

API (JSON):
    GET  /api/status                    who owns the hardware: idle / ui (run started here) / external (VS Code ...)
    GET  /api/project                   root, [tool.asl], stations folder, log folder
    GET  /api/stations                  every station file (lines, via sections, power, nodes, dut; secrets as ***)
    POST /api/stations/<name>/check     the station check (what a Bench does when it is made) as OK / problem items
    POST /api/stations/import           a station file from elsewhere -> stations/<name>.toml (checked)
    GET  /api/schema                    what the station editor offers (vias, settings, power types ...)
    GET  /api/stations/<name>/file      the file as written, and its text
    POST /api/stations/<name>/validate  the station check on the file as it is: problems, project channels
    POST /api/stations/<name>/save      {data, force, dry_run}: checked, then written (comments stay)
    POST /api/stations                  {name, copy_from}: a new station file
    POST /api/default-station           {name}: [tool.asl] station of pyproject.toml
    GET  /api/tests[?refresh=1]         collected tests with their @spec (pytest --collect-only, cached)
    GET  /api/source?path=tests/x.py    a text file of the project (read only)
    GET  /api/runs                      run folders of the log folder (Bench(log_dir)), newest first
    GET  /api/runs/<run>/results        results.jsonl: steps, checks, rule violations and log lines per ended test
    GET  /api/messages                  message classes (fields, offsets) and the objects project modules make; "missing":
                                        modules with messages that no [tool.asl] setting reaches
    POST /api/messages/class            {file, class}: its fields as written, editable or why not (message_edit.py)
    POST /api/messages/edit             {op: add|edit, file, class, base, fields, doc, object, dry_run, sha}: diff,
                                        lines using a removed field; written with a backup
    POST /api/messages/add              {modules}: adds them to [tool.asl] messages of pyproject.toml (.bak first)
    POST /api/via/describe              {classes: ["module:Class"]}: line_keys, required, [<via>] settings, config_keys
    POST /api/adapter/new               {name, kind: link|raw, line_keys, required, settings, description}: writes an
                                        adapter skeleton beside the header (adapters/<name>.py), gives its module:Class
    GET  /api/parts                     Dut and Node subclasses of the project (ast): [dut] class, [nodes] name = class
    POST /api/variants/new              {name, kind: own|base, base, dry_run}: a template row in VARIANTS (+ files)
    POST /api/node/new                  {class, scenario}: writes an empty Node skeleton beside the header
    POST /api/dut/new                   {class, heartbeat: "module:NAME", ready}: writes a Dut skeleton beside the header
    GET  /api/rules                     default rules + the project's common rules ([tool.asl] rules)
    GET  /api/runs/<run>                summary; /report: results (TEST_END), spec.csv, errors.log, violations
    GET  /api/runs/<run>/live?offset=N  new boundary rows of traffic.csv as events (run/test start and end)
    GET  /api/runs/<run>/traffic?offset=N   new RX / TX rows of traffic.csv
    GET  /api/runs/<run>/file/<name>    traffic.csv, errors.log, spec.csv
    POST /api/run                       {station, tests: [node ids], keyword}: starts pytest (bench open: inside it)
    POST /api/run/stop                  stops it like Ctrl+C
    POST /api/measure                   {run, signals: [[stream, path]], points}: signals of a run on one time grid
    GET  /api/bench                     the interactive bench: open, run, question, log, and the bench's state
    POST /api/bench/open                {station}: opens a Bench in a process of its own (no run may go)
    POST /api/bench/close               closes it
    POST /api/bench/cmd                 {cmd, ...}: power, power_cycle, dut_request, node_set, node_close, node_open,
                                        link, service, create, set, send, send_raw, start, stop, remove
                                        (asl_testing.ui.bench_worker)
    POST /api/runs/<run>/make_report    asl-report for that run (report.html, doors/*.csv, test_report.docx)
    GET  /api/docs/<name>               docs/kilavuz/<name>.html (arayuz_kilavuzu, kod_kilavuzu)
    POST /api/bench/answer              {yes}: the answer to a manual step
    GET  /api/source/decorators?path=&cls=&func=   @spec / @precondition / @after_event / @rules of a test or class
    POST /api/source/decorators         {path, cls, func, changes, sha, dry_run}: the diff, or written (backup first)
    GET  /api/uts?station=              the HttpCom (UTS) service of a station: start mode, exe, started here, ready
    POST /api/uts/start|stop            {station, via}: start the exe by hand / stop the one started here (uts_service)
    POST /api/rules/add                 {target common|suite|test, rule, path, cls, func, sha, dry_run}: a rule written
                                        as code (rules_edit): the diff, or written (backup first)
    POST /api/decode                    {rows: [{message, data}]}: the fields of traffic rows by the message classes
    GET  /api/fs/list?path=             folders of a folder (the folder picker of the project wizard)
    GET  /api/project/inspect?path=     what a folder holds: pyproject, [tool.asl], what a link can point at
    GET  /api/project/recent            projects opened before (~/.asl-ui/recent.json)
    GET  /api/project/template          a new project's channels and header (asl_testing.ui.scaffold)
    POST /api/project/new               {root, name, channels, header, example, git}: writes it, then opens it
    POST /api/project/open              {root}: the interface goes on with another project
    POST /api/project/link              {root, settings}: [tool.asl] into its pyproject.toml, then opens it
    POST /api/project/save_as           {root, skeleton, name, open}: a copy without logs / local.toml / .venv
    GET  /api/header                    the header of the project (asl_testing.ui.header_edit)
    POST /api/header                    {spec, sha, dry_run}: the diff and what it does to the messages, or written

A POST must carry the header X-ASL: 1 (a page of another site cannot send it without asking first).
"""

__author__ = "İsmail Baysal"

import argparse
import json
import mimetypes
import secrets
import signal
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, unquote, urlparse

from asl_testing.ui import adapter_new, decorators, header_edit, instance, launcher, rules_edit, scaffold, station_edit, variant_new, message_edit
from asl_testing.ui.project import Project, StationError, find_root
from asl_testing.ui.runner import Busy, Runner
from asl_testing.ui.bench_session import BenchSession
from asl_testing.ui.runs import Runs, split_result, split_station

STATIC = Path(__file__).resolve().parent / "static"
RUN_FILES = {"traffic.csv", "errors.log", "spec.csv", "results.jsonl", "report.html", "test_report.docx"}
VERSION = "2"
OUTCOMES = {"PASSED": "passed", "FAILED": "failed", "ERROR": "error", "SKIPPED": "skipped", "UNKNOWN": "error"}


def _epoch(text: str) -> float:
    """ "2026-12-18 17:36:46.121" (local time of the bench) -> seconds since the epoch."""
    try:
        main, _, frac = text.partition(".")
        return time.mktime(time.strptime(main, "%Y-%m-%d %H:%M:%S")) + float(f"0.{frac or 0}")
    except ValueError:
        return time.time()


RECENT = Path.home() / ".asl-ui" / "recent.json"
RECENT_MAX = 12


def recent(add: Optional[Path] = None) -> list:
    """Projects opened before, newest first; add puts one at the top."""
    try:
        items = json.loads(RECENT.read_text(encoding="utf-8"))
        items = [i for i in items if isinstance(i, dict) and i.get("root")]
    except (OSError, ValueError):
        items = []
    if add is not None:
        items = [{"root": str(add), "name": add.name, "t": time.time()}] + [i for i in items if i["root"] != str(add)]
        items = items[:RECENT_MAX]
        try:
            RECENT.parent.mkdir(parents=True, exist_ok=True)
            RECENT.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
    return [{**i, "exists": Path(i["root"]).is_dir()} for i in items]


def list_dirs(path: str) -> dict:
    """Folders of a folder for the folder picker (hidden ones and caches left out)."""
    folder = Path(path).expanduser() if path else Path.home()
    folder = folder.resolve()
    if not folder.is_dir():
        raise FileNotFoundError(str(folder))
    dirs = []
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except PermissionError:
        entries = []
    for p in entries:
        try:
            if p.is_dir() and not p.name.startswith(".") and p.name not in scaffold.COPY_SKIP:
                dirs.append({"name": p.name, "path": str(p), "project": (p / "pyproject.toml").is_file()})
        except OSError:
            continue
    roots = []
    if sys.platform == "win32":
        import string                                   # noqa: PLC0415
        roots = [f"{d}:\\" for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
    return {"path": str(folder), "parent": str(folder.parent) if folder.parent != folder else "", "dirs": dirs[:500],
            "home": str(Path.home()), "roots": roots, "empty": not any(folder.iterdir()),
            "project": (folder / "pyproject.toml").is_file()}


class App:
    def __init__(self, project: Project, token: str = ""):
        self.token = token
        self.note: Optional[dict] = None                # port, local, url of this server (instance note)
        self._switch_lock = threading.Lock()
        self._use(project)

    def _use(self, project: Project) -> None:
        self.project = project
        self.runs = Runs(project.results)
        self.runner = Runner(project, self.runs)
        self.bench = BenchSession(project, self.runner)
        self._tests: Optional[dict] = None
        self._variants: Optional[dict] = None           # what asl_testing.ui.variantinfo found, with the tests
        self._tests_lock = threading.Lock()
        self._begun: dict = {}                          # run -> {test name: time of its TEST_BEGIN}

    def busy(self) -> bool:
        return bool(self.runner.status()["busy"] or self.bench.is_open)

    def switch(self, root: str) -> dict:
        """The interface goes on with the project in root (no run, no open bench)."""
        folder = Path(root).expanduser().resolve()
        if not folder.is_dir():
            raise FileNotFoundError(str(folder))
        if find_root(folder) != folder:
            raise ValueError(f"{folder}: no pyproject.toml (or pytest.ini) in this folder: link it first")
        with self._switch_lock:
            if self.busy():
                raise Busy("a run or the bench is going: close it before opening another project")
            old = self.project.root
            project = Project(folder, python=self.project.python)
            self._use(project)
            if self.note and old != project.root:
                instance.remove(old)
                instance.write(project.root, self.note["port"], self.note["local"], self.note["url"], self.token)
        recent(project.root)
        return project.info()

    def tests(self, refresh: bool = False) -> dict:
        with self._tests_lock:
            if self._tests is None or refresh:
                found = self.project.tests()
                if self.project.settings.get("variants"):
                    self._variants = self.project.variants(found["tests"])
                self._tests = {**found, "collected": time.time()}
            return self._tests

    def variants(self) -> dict:
        """The variants of the project; {"variants": []} without [tool.asl] variants."""
        if not self.project.settings.get("variants"):
            return {"spec": "", "error": "", "variants": []}
        with self._tests_lock:
            if self._variants is None:
                self._variants = self.project.variants([])
            return self._variants

    def live(self, run: str, offset: int) -> dict:
        """The boundary rows of traffic.csv as the events the page follows (run_start, test_start, test_end, run_end,
        event); a test is named by its pytest node id when the bench wrote module.Class.method (unittest)."""
        tail = self.runs.tail(run, "live", offset)
        tests = (self._tests or {}).get("tests", [])
        by_name = {t.get("dotted") or t["id"]: t for t in tests}
        by_name.update({t["id"]: t for t in tests})
        events, begun = [], self._begun.setdefault(run, {})
        for row in tail["lines"]:
            t, kind, text = _epoch(row[0]), row[2], row[4]
            if kind == "RUN_BEGIN":
                events.append({"type": "run_start", "t": t, "station": split_station(text)[0],
                               "total": self.runner.total(tests, run),
                               "pid": None})
            elif kind == "RUN_END":
                events.append({"type": "run_end", "t": t, "summary": self.runs.summary(run).get("summary", {})})
            elif kind in ("TEST_BEGIN", "TEST_END"):
                name, result = split_result(text) if kind == "TEST_END" else (text, "")
                test = by_name.get(name, {})
                ident = test.get("id", name)
                tc = test.get("tc_id") or test.get("name") or name.rsplit(".", 1)[-1].rsplit("::", 1)[-1]
                if kind == "TEST_BEGIN":
                    begun[name] = t
                    events.append({"type": "test_start", "t": t, "id": ident, "tc_id": tc, "name": name})
                else:
                    events.append({"type": "test_end", "t": t, "id": ident, "tc_id": tc, "name": name,
                                   "outcome": OUTCOMES.get(result, "error"), "result": result,
                                   "duration_s": round(t - begun.pop(name, t), 3), "message": ""})
            elif kind == "UI_RUN_BEGIN":                # a run inside the bench of the page
                sel = self.bench.selection
                total = len(tests) if not sel else sum(
                    1 for x in tests if any(x["id"] == s or x["id"].startswith(s.rstrip("/") + ("::" if s.endswith(".py") else "/"))
                                            for s in sel))
                events.append({"type": "run_start", "t": t, "station": self.bench.station, "total": total,
                               "pid": None, "in_bench": True})
            elif kind == "UI_RUN_END":
                events.append({"type": "run_end", "t": t, "summary": self.runs.summary(run).get("summary", {}),
                               "in_bench": True, "code": text})
            elif kind in ("SUITE_BEGIN", "SUITE_END", "EVENT_BEGIN", "EVENT_END"):
                events.append({"type": kind.lower(), "t": t, "name": text})
            else:                                       # a boundary of a newer bench: shown as it is
                events.append({"type": "marker", "t": t, "kind": kind, "name": text})
        return {"offset": tail["offset"], "lines": events, "size": tail["size"]}

    def check(self, name: str) -> dict:
        """The station check as the OK / problem items of the page."""
        result = station_edit.validate(self.project, name)
        items = [{"what": "station", "ok": True, "detail": f"{len(result.get('channels', []))} channels"}] \
            if result.get("ok") else [{"what": p.split(":", 1)[0], "ok": False, "detail": p} for p in result["problems"]]
        return {"command": "check", "station": name, "code": 0 if result.get("ok") else 1, "items": items,
                "output": "", "error": ""}


class Handler(BaseHTTPRequestHandler):
    app: App                                            # set by serve()
    server_version = "asl-ui/" + VERSION

    def log_message(self, fmt, *args):                  # quiet: the API is polled
        pass

    # ---------------------------------------------------------------- plumbing

    def _send(self, code: int, body: bytes, kind: str = "application/json; charset=utf-8", extra=None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"))

    def _error(self, code: int, message: str) -> None:
        self._json({"error": message}, code)

    def _authorized(self, query: dict) -> bool:
        token = self.app.token
        if not token:
            return True
        given = self.headers.get("X-ASL-Token") or (query.get("token") or [""])[0]
        return secrets.compare_digest(given, token)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1_000_000:
            raise ValueError("body too large")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    # ---------------------------------------------------------------- GET

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        parts = [unquote(p) for p in url.path.split("/") if p]
        if parts[:1] != ["api"]:
            return self._static(url.path)
        if not self._authorized(query):
            return self._error(401, "token required")
        try:
            self._get(parts[1:], query)
        except (FileNotFoundError, StationError) as error:
            self._error(404, str(error))
        except Exception as error:                      # noqa: BLE001 - the interface shows it
            self._error(500, f"{type(error).__name__}: {error}")

    def _get(self, parts: list, query: dict) -> None:
        app = self.app
        q = lambda k, d="": (query.get(k) or [d])[0]                                  # noqa: E731
        if parts == ["status"]:
            status = app.runner.status()
            if app.bench.is_open:                       # the page's own bench owns the hardware
                status.update(busy=True, owner="bench", run=app.bench.run, in_bench=True,
                              output=list(app.bench.test_output)[-60:], returncode=app.bench.test_code,
                              argv=app.bench.test_args)
                if app.bench.testing:                   # a run inside it: the page follows it like its own run
                    status.update(owner="ui")
            return self._json({**status, "version": VERSION, "bench_open": app.bench.is_open})
        if parts == ["bench"]:
            return self._json(app.bench.status())
        if parts == ["uts"]:
            return self._json(app.project.uts_service(q("station") or str((app.project.settings or {}).get("station") or ""), "status"))
        if parts == ["source", "decorators"]:
            found = decorators.read(app.project, q("path"), q("cls"), q("func"))
            return self._json({**found, "defined": (app._tests or {}).get("conditions", {})})
        if parts == ["project"]:
            return self._json(app.project.info())
        if parts == ["fs", "list"]:
            return self._json(list_dirs(q("path")))
        if parts == ["project", "inspect"]:
            return self._json(scaffold.inspect(Path(q("path"))))
        if parts == ["project", "recent"]:
            return self._json({"recent": recent(), "current": str(app.project.root)})
        if parts == ["project", "template"]:
            channels = scaffold.default_channels()
            return self._json({"channels": channels, "protocols": list(scaffold.PROTOCOLS),
                               "header": header_edit.template(f"Channels.{channels[0]['attr']}")})
        if parts == ["header"]:
            return self._json({**header_edit.read(app.project), "layout": header_edit.layout(app.project)})
        if parts == ["stations"]:
            return self._json({"stations": app.project.stations(),
                               "default": app.project.settings.get("station", "")})
        if len(parts) == 2 and parts[0] == "stations":
            return self._json(app.project.station(parts[1]))
        if parts == ["schema"]:
            return self._json(station_edit.schema())
        if len(parts) == 3 and parts[0] == "stations" and parts[2] == "file":
            return self._json(station_edit.read(app.project.stations_dir, parts[1]))
        if parts == ["variants"]:
            return self._json(app.variants())
        if parts == ["parts"]:
            found = scaffold.candidates(app.project.root)
            mine = lambda xs: [x for x in xs if not x.startswith("asl_testing.")]       # noqa: E731
            return self._json({"duts": mine(found.get("duts", [])), "nodes": mine(found.get("nodes", []))})
        if parts == ["messages"]:
            return self._json(app.project.messages())
        if parts == ["rules"]:
            return self._json(app.project.rules((app._tests or {}).get("tests", [])))
        if parts == ["tests"]:
            return self._json(app.tests(refresh=q("refresh") == "1"))
        if parts == ["source"]:
            return self._json({"path": q("path"), "text": app.project.source(q("path"))})
        if len(parts) == 2 and parts[0] == "docs":            # the HTML guides (Yardım menüsü)
            return self._send(200, app.project.doc(parts[1]).read_bytes(), "text/html; charset=utf-8")
        if parts == ["runs"]:
            return self._json({"runs": app.runs.list(), "results": str(app.project.results)})
        if len(parts) >= 2 and parts[0] == "runs":
            run = parts[1]
            if len(parts) == 2:
                return self._json(app.runs.summary(run))
            if parts[2:] == ["report"]:
                return self._json(app.runs.report(run))
            if parts[2:] == ["live"]:
                return self._json(app.live(run, int(q("offset", "0") or 0)))
            if parts[2:] == ["results"]:
                return self._json(app.runs.results(run))
            if parts[2:] == ["traffic"]:
                return self._json(app.runs.tail(run, "traffic", int(q("offset", "0") or 0)))
            if len(parts) == 4 and parts[2] == "file" and parts[3] in RUN_FILES:
                path = app.runs._path(run) / parts[3]
                if not path.is_file():
                    raise FileNotFoundError(parts[3])
                kind = mimetypes.guess_type(path.name)[0] or "text/plain"
                extra = {} if path.suffix == ".html" else {"Content-Disposition": f'attachment; filename="{path.name}"'}
                return self._send(200, path.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text") else ""),
                                  extra)
        self._error(404, "unknown path")

    # ---------------------------------------------------------------- POST

    def do_POST(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        parts = [unquote(p) for p in url.path.split("/") if p]
        if parts[:1] != ["api"]:
            return self._error(404, "unknown path")
        if self.headers.get("X-ASL") != "1":
            return self._error(403, "header X-ASL: 1 required")
        if not self._authorized(query):
            return self._error(401, "token required")
        app = self.app
        try:
            body = self._body()
            if parts[1:] == ["bench", "open"]:
                return self._json(app.bench.open(str(body.get("station") or "")))
            if parts[1:] == ["bench", "close"]:
                return self._json(app.bench.close())
            if parts[1:] == ["bench", "answer"]:
                return self._json(app.bench.answer(bool(body.get("yes"))))
            if len(parts) == 4 and parts[1] == "runs" and parts[3] == "make_report":
                return self._json(app.project.make_report(app.runs._path(parts[2])))
            if parts[1:] == ["bench", "cmd"]:
                args = {k: v for k, v in body.items() if k != "cmd"}
                return self._json(app.bench.request(str(body.get("cmd") or ""), **args))
            if parts[1:] == ["run"] and app.bench.is_open:   # inside the open bench (asl_testing.ui.inbench)
                return self._json(app.bench.run_tests(tests=body.get("tests") or [],
                                                      keyword=str(body.get("keyword") or "")))
            if parts[1:] == ["run"]:
                return self._json(app.runner.start(station=str(body.get("station") or ""),
                                                   tests=body.get("tests") or [],
                                                   keyword=str(body.get("keyword") or "")))
            if parts[1:] == ["decode"]:
                rows = body.get("rows")
                if not isinstance(rows, list) or len(rows) > 200:
                    raise ValueError("rows: a list of at most 200 {message, data} expected")
                return self._json({"rows": app.project.decode(rows)})
            if parts[1:] in (["uts", "start"], ["uts", "stop"]):
                if app.runner.status()["busy"] or app.bench.is_open:
                    raise Busy("a run or the bench is going: start / stop the service when it ends")
                result = app.project.uts_service(str(body.get("station") or ""), parts[2], str(body.get("via") or "httpcom"))
                if result.get("error"):
                    raise ValueError(result["error"])
                return self._json(result)
            if parts[1:] == ["rules", "add"]:
                args = dict(path=str(body.get("path") or ""), cls=str(body.get("cls") or ""),
                            func=str(body.get("func") or ""))
                target, rule = str(body.get("target") or ""), body.get("rule") or {}
                if body.get("dry_run", True):
                    result = rules_edit.plan(app.project, target, rule, **args)
                    return self._json({k: v for k, v in result.items() if k not in ("text", "file")})
                if app.runner.status()["busy"] or app.bench.is_open:
                    raise Busy("a run or the bench is going: the files are locked until it ends")
                result = rules_edit.apply(app.project, target, rule, sha=str(body.get("sha") or ""),
                                          backup_dir=app.project.results / ".source-backup", **args)
                app._tests = None                       # collected again with the new @rules
                return self._json(result)
            if parts[1:] == ["source", "decorators"]:
                args = (app.project, str(body.get("path") or ""), str(body.get("cls") or ""),
                        str(body.get("func") or ""), body.get("changes") or {})
                if body.get("dry_run", True):
                    result = decorators.plan(*args)
                    return self._json({k: v for k, v in result.items() if k != "text"})
                if app.runner.status()["busy"] or app.bench.is_open:
                    raise Busy("a run or the bench is going: test files are locked until it ends")
                result = decorators.apply(*args, sha=str(body.get("sha") or ""),
                                          backup_dir=app.project.results / ".source-backup")
                app._tests = None                       # collected again with the new decorators
                return self._json(result)
            if parts[1:] == ["project", "new"]:
                result = scaffold.create(Path(str(body.get("root") or "")), str(body.get("name") or ""),
                                         body.get("channels") or [], body.get("header") or None,
                                         example=bool(body.get("example", True)), git=bool(body.get("git")),
                                         variants=body.get("variants") or [])
                check = Project(Path(result["root"]), python=app.project.python).tests(timeout=120)
                result["check"] = {"tests": len(check["tests"]), "code": check["code"], "error": check["error"]}
                if body.get("open", True):
                    result["project"] = app.switch(result["root"])
                return self._json(result)
            if parts[1:] == ["via", "describe"]:
                return self._json(app.project.describe_vias(body.get("classes") or []))
            if parts[1:] == ["adapter", "new"]:
                if app.busy():
                    raise Busy("a run or the bench is going: project files are locked until it ends")
                return self._json(adapter_new.create(app.project, str(body.get("name") or ""),
                                                     str(body.get("kind") or "link"), body.get("line_keys") or [],
                                                     body.get("required") or [], body.get("settings") or [],
                                                     str(body.get("description") or "")))
            if parts[1:] == ["dut", "new"]:
                if app.busy():
                    raise Busy("a run or the bench is going: project files are locked until it ends")
                return self._json(adapter_new.create_dut(app.project, str(body.get("class") or ""),
                                                         str(body.get("heartbeat") or ""), str(body.get("ready") or "")))
            if parts[1:] == ["variants", "new"]:
                args = dict(name=str(body.get("name") or ""), kind=str(body.get("kind") or "own"),
                            base=str(body.get("base") or ""))
                if body.get("dry_run", True):
                    result = variant_new.plan(app.project, **args)
                    return self._json({k: v for k, v in result.items() if k != "table_text"})
                if app.busy():
                    raise Busy("a run or the bench is going: project files are locked until it ends")
                result = variant_new.apply(app.project, backup_dir=app.project.results / ".source-backup", **args)
                app._variants = None                    # read again with the new row
                return self._json({k: v for k, v in result.items() if k != "table_text"})
            if parts[1:] == ["node", "new"]:
                if app.busy():
                    raise Busy("a run or the bench is going: project files are locked until it ends")
                return self._json(adapter_new.create_node(app.project, str(body.get("class") or ""),
                                                          str(body.get("scenario") or "")))
            if parts[1:] == ["messages", "class"]:
                return self._json(message_edit.read(app.project, str(body.get("file") or ""), str(body.get("class") or "")))
            if parts[1:] == ["messages", "edit"]:
                op, rel, cls = str(body.get("op") or ""), str(body.get("file") or ""), str(body.get("class") or "")
                if op == "edit":
                    planned = message_edit.plan_edit(app.project, rel, cls, body.get("fields") or [], body.get("doc"))
                elif op == "add":
                    planned = message_edit.plan_add(app.project, rel, cls, str(body.get("base") or ""),
                                                    body.get("fields") or [], str(body.get("doc") or ""),
                                                    body.get("object") or None)
                else:
                    raise ValueError('op: "add" or "edit"')
                if body.get("dry_run", True):
                    out = {k: v for k, v in planned.items() if k != "text"}
                    if "object" in out:
                        out["object"] = {k: v for k, v in out["object"].items() if k != "text"}
                    return self._json(out)
                if app.busy():
                    raise Busy("a run or the bench is going: the files are locked until it ends")
                result = message_edit.apply(app.project, planned, str(body.get("sha") or ""),
                                            app.project.results / ".source-backup", str(body.get("object_sha") or ""))
                app._tests = None
                return self._json(result)
            if parts[1:] == ["messages", "add"]:
                if app.busy():
                    raise Busy("a run or the bench is going: pyproject.toml is locked until it ends")
                result = scaffold.add_messages(app.project.root, body.get("modules") or [])
                app._tests = None                       # collected again with the new modules
                return self._json(result)
            if parts[1:] == ["project", "open"]:
                return self._json(app.switch(str(body.get("root") or "")))
            if parts[1:] == ["project", "link"]:
                if not isinstance(body.get("settings"), dict):
                    raise ValueError("settings: the [tool.asl] values expected")
                result = scaffold.link(Path(str(body.get("root") or "")), body["settings"])
                if body.get("open", True):
                    result["project"] = app.switch(result["root"])
                return self._json(result)
            if parts[1:] == ["project", "save_as"]:
                result = scaffold.save_as(app.project.root, Path(str(body.get("root") or "")),
                                          skeleton=bool(body.get("skeleton")), name=str(body.get("name") or ""))
                if body.get("open"):
                    result["project"] = app.switch(result["root"])
                return self._json(result)
            if parts[1:] == ["header"]:
                spec = body.get("spec")
                if not isinstance(spec, dict):
                    raise ValueError("spec: the header expected")
                if body.get("dry_run", True):
                    result = header_edit.plan(app.project, spec)
                    return self._json({k: v for k, v in result.items() if k != "text"})
                if app.busy():
                    raise Busy("a run or the bench is going: the header is locked until it ends")
                result = header_edit.apply(app.project, spec, sha=str(body.get("sha") or ""),
                                           backup_dir=app.project.results / ".source-backup")
                app._tests = None
                return self._json(result)
            if parts[1:] == ["measure"]:
                signals = body.get("signals") or []
                if not isinstance(signals, list) or len(signals) > 32:
                    raise ValueError("signals: a list of at most 32 [stream id, path] expected")
                return self._json(app.project.measure(app.runs._path(str(body.get("run") or "")), signals,
                                                      int(body.get("points") or 300)))
            if parts[1:] == ["run", "stop"]:
                if app.bench.testing:
                    return self._json(app.bench.stop_tests())
                return self._json(app.runner.stop())
            editing = parts[1:] in (["stations"], ["default-station"], ["stations", "import"]) or (
                len(parts) == 4 and parts[1] == "stations" and (
                    parts[3] == "variant" or parts[3] == "save" and not body.get("dry_run")))
            if editing and (app.runner.status()["busy"] or app.bench.is_open):
                raise Busy("a run is going: station files are locked until it ends")
            if parts[1:] == ["stations", "import"]:
                return self._json(station_edit.import_text(app.project, str(body.get("name") or ""),
                                                           str(body.get("text") or ""), force=bool(body.get("force"))))
            if parts[1:] == ["stations"]:
                return self._json(station_edit.create(app.project, str(body.get("name") or ""),
                                                      str(body.get("copy_from") or "")))
            if parts[1:] == ["default-station"]:
                return self._json(station_edit.set_default(app.project, str(body.get("name") or "")))
            if len(parts) == 4 and parts[1] == "stations" and parts[3] == "save":
                if not isinstance(body.get("data"), dict):
                    raise ValueError("data: the content of the file expected")
                return self._json(station_edit.save(app.project, parts[2], body["data"],
                                                    force=bool(body.get("force")), dry_run=bool(body.get("dry_run"))))
            if len(parts) == 4 and parts[1] == "stations" and parts[3] == "variant":
                names = [v["name"] for v in app.variants()["variants"]]
                return self._json(station_edit.set_variant(app.project, parts[2], str(body.get("variant") or ""), names))
            if len(parts) == 4 and parts[1] == "stations" and parts[3] == "validate":
                return self._json(station_edit.validate(app.project, parts[2]))
            if len(parts) == 4 and parts[1] == "stations" and parts[3] in ("status", "check"):
                return self._json(app.check(parts[2]))
            if len(parts) == 4 and parts[1] == "stations" and parts[3] == "apply":
                raise ValueError("nothing to apply: the adapters set the station up when the bench opens "
                                 "(RealUtsAdapter: UTS, INI, configs)")
            self._error(404, "unknown path")
        except Busy as error:
            self._error(409, str(error))
        except FileNotFoundError as error:
            self._error(404, str(error))
        except (ValueError, StationError) as error:          # HeaderError, ScaffoldError too
            self._error(400, str(error))
        except PermissionError as error:
            self._error(403, str(error))
        except Exception as error:                      # noqa: BLE001
            self._error(500, f"{type(error).__name__}: {error}")

    # ---------------------------------------------------------------- page

    def _static(self, path: str) -> None:
        rel = path.lstrip("/") or "index.html"
        file = (STATIC / rel).resolve()
        if not file.is_relative_to(STATIC) or not file.is_file():
            file = STATIC / "index.html"                # the page handles its own views
        if not file.is_file():
            return self._send(200, b"asl-ui: the page is not built (ui/web: npm run build)", "text/plain")
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript",):
            kind += "; charset=utf-8"
        self._send(200, file.read_bytes(), kind)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second server bind a port that is in use: never ask for it there.
    allow_reuse_address = sys.platform != "win32"


def serve(root: Optional[str] = None, host: str = "127.0.0.1", port: int = 8765, token: str = "",
          results: Optional[str] = None, open_browser: bool = False) -> ThreadingHTTPServer:
    project = Project(Path(root) if root else None, results=results)
    handler = type("AslHandler", (Handler,), {"app": App(project, token)})
    return _Server((host, port), handler)


DEFAULT_PORT = 8765
PORT_TRIES = 20


def _bind(args) -> ThreadingHTTPServer:
    """Starts on --port; without --port, on the first free port from 8765 on."""
    ports = [args.port] if args.port else range(DEFAULT_PORT, DEFAULT_PORT + PORT_TRIES)
    last = None
    for port in ports:
        try:
            return serve(args.root, args.host, port, args.token, args.results)
        except OSError as error:
            last = error
    raise SystemExit(f"asl-ui: no free port ({ports[0]}..{ports[-1]}): {last}")


def main(argv: Optional[list] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["init"]:
        return _init(argv[1:])
    if argv[:1] == ["new"]:
        return _new(argv[1:])
    parser = argparse.ArgumentParser(prog="asl-ui", description="Web interface of a test project. "
                                     "'asl-ui init' writes asl-ui.bat / asl-ui.sh and a VS Code task; "
                                     "'asl-ui new <folder>' makes a new project.")
    parser.add_argument("--root", help="project folder (default: nearest pyproject.toml / pytest.ini upwards)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0: other computers too)")
    parser.add_argument("--port", type=int, default=0, help=f"port (default: first free from {DEFAULT_PORT})")
    parser.add_argument("--token", default="", help="required by every API call (X-ASL-Token or ?token=)")
    parser.add_argument("--results", help="run folders (default: [tool.asl] logs, else logs/runs: Bench(log_dir=...))")
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    parser.add_argument("--new", action="store_true", help="start even if this project's interface is running")
    args = parser.parse_args(argv)
    root = Project(Path(args.root) if args.root else None, results=args.results).root

    if not args.new:
        note = instance.running(root)
        if note:
            print(f"asl-ui: already running for {root}: {note['url']}")
            if args.open:
                webbrowser.open(note["url"])
            return 0

    if args.host not in ("127.0.0.1", "localhost", "::1") and not args.token:
        print("asl-ui: listening on other computers without --token: anyone on the network can start runs",
              file=sys.stderr)
    args.root = str(root)
    server = _bind(args)
    app = server.RequestHandlerClass.app
    port = server.server_address[1]
    local = "127.0.0.1" if args.host in ("0.0.0.0", "::", "") else args.host
    url = f"http://{local}:{port}/"
    if args.token:
        url += f"?token={args.token}"
    instance.write(root, port, local, url, args.token)
    app.note = {"port": port, "local": local, "url": url}
    recent(root)
    print(f"asl-ui: project {app.project.root}")
    print(f"asl-ui: {url}  (Ctrl+C stops)")
    if args.open:
        webbrowser.open(url)
    _stop_on_signals()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        instance.remove(app.project.root)
        app.runner.stop(wait=5)
        app.bench.close(wait=10)
        server.server_close()
    return 0


def _stop(signum, frame):
    raise KeyboardInterrupt


def _stop_on_signals() -> None:
    """kill / closing the console window (SIGBREAK on Windows) stops like Ctrl+C: the run and the note go too."""
    for name in ("SIGTERM", "SIGBREAK", "SIGHUP"):
        if hasattr(signal, name):
            try:
                signal.signal(getattr(signal, name), _stop)
            except (ValueError, OSError):           # not the main thread
                pass


def _init(argv: list) -> int:
    parser = argparse.ArgumentParser(prog="asl-ui init", description="Writes asl-ui.bat (double click), "
                                     "asl-ui.sh and the VS Code task. Existing files are kept.")
    parser.add_argument("--root", help="project folder (default: nearest pyproject.toml / pytest.ini upwards)")
    parser.add_argument("--vscode", help="the .vscode folder to use (default: <root>/.vscode)")
    args = parser.parse_args(argv)
    root = Project(Path(args.root) if args.root else None).root
    for line in launcher.init(root, Path(args.vscode) if args.vscode else None):
        print(line)
    return 0


def _new(argv: list) -> int:
    parser = argparse.ArgumentParser(prog="asl-ui new", description="Makes a new project in an empty folder: "
                                     "pyproject.toml, lib/project, lib/icd, stations/sim.toml, test_cases.")
    parser.add_argument("folder")
    parser.add_argument("--name", help="name of the project (default: the folder's name)")
    parser.add_argument("--channel", action="append", default=[], metavar="[ATTR=]name:protocol:interface",
                        help="a channel, e.g. CONTROL=rs422.p0:rs422:0 (again for more; default: one rs422 channel)")
    parser.add_argument("--variant", action="append", default=[], metavar="NAME",
                        help="a variant of the device, e.g. A (again for more; default: a project without variants)")
    parser.add_argument("--no-example", action="store_true", help="no example message and test")
    parser.add_argument("--git", action="store_true", help="git init")
    args = parser.parse_args(argv)
    channels = []
    for text in args.channel:
        attr, _, rest = text.rpartition("=")
        name, _, more = rest.partition(":")
        protocol, _, iface = more.partition(":")
        channels.append({"attr": attr, "name": name, "protocol": protocol or "rs422", "interface": int(iface or 0)})
    folder = Path(args.folder)
    try:
        result = scaffold.create(folder, args.name or folder.resolve().name, channels or scaffold.default_channels(),
                                 example=not args.no_example, git=args.git, variants=args.variant)
    except ValueError as error:
        print(f"asl-ui new: {error}", file=sys.stderr)
        return 2
    for rel in result["files"]:
        print(f"wrote  {Path(result['root']) / rel}")
    for line in result["launcher"]:
        print(line)
    print(f"asl-ui new: open it with  asl-ui --root {result['root']} --open  (or double click asl-ui.bat)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
