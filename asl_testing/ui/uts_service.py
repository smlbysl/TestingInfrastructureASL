"""The HttpCom (UTS) service of a station, by hand from the interface: its state, start and stop.

A station chooses how the service is started, in the section of its via (RealUtsAdapter or a class of its own):

    [httpcom]
    start = true     # automatic: the adapter starts the exe when the bench opens and UTS does not answer
    start = false    # by hand: the adapter only connects; the service is started before (here, or by the operator)

Start here runs the exe of the section (exe, relative to the station file; default: the package's service folder) in
a session of its own, so it outlives the interface; its pid is kept in <logs>/.uts-service.json. Stop ends only the
process started here (a service started by someone else is not touched). Ready asks the adapter (make_wrapper() and
is_ready()): until the local AI has written those, the answer is "unknown".

`python -m asl_testing.ui.uts_service --root R --station S status|start|stop` prints JSON (asl-ui runs it in a process
of its own, with the project's Python).
"""

__author__ = "İsmail Baysal"

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":                                 # os.kill would end the process on Windows
        import ctypes
        kernel32 = ctypes.windll.kernel32               # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                                # a child of ours that ended: not alive
        done, _ = os.waitpid(pid, os.WNOHANG)
        return done == 0
    except ChildProcessError:
        return True


def _services(project, station: str) -> list:
    """The vias of the station whose adapter is a RealUtsAdapter: [{via, cls, section, adapter class}]."""
    from asl_testing.adapter.uts.real import RealUtsAdapter
    from asl_testing.bench.station import Station
    import re
    if not re.match(r"^[\w.-]+$", station or ""):
        raise ValueError(f"station: {station!r} is not a station name")
    path = project.stations_dir / f"{station}.toml"
    if not path.is_file():
        raise ValueError(f"station {station!r}: {path} is not there")
    st = Station.load(path)
    out = []
    used = {line.get("via") for line in st.interfaces.values()}
    for via in sorted(v for v in used if isinstance(v, str)):
        section = dict(st.sections.get(via, {}))
        try:
            build = st.builder(via, section.pop("class", None))
        except ValueError:
            continue
        if not (isinstance(build, type) and issubclass(build, RealUtsAdapter)):
            continue
        for key in getattr(build, "path_settings", ()):
            if isinstance(section.get(key), str):
                section[key] = (path.parent / section[key]).resolve()
        out.append({"via": via, "build": build, "section": section})
    return out


def _state_file(project) -> Path:
    return project.results / ".uts-service.json"


def _read_state(project) -> dict:
    try:
        return json.loads(_state_file(project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(project, state: dict) -> None:
    f = _state_file(project)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _adapter(found: dict):
    build, section = found["build"], dict(found["section"])
    return build({}, **section)


def _ready(adapter) -> tuple:
    """(True/False/None, why): None while make_wrapper / is_ready are not written."""
    try:
        adapter.wrapper = adapter.make_wrapper()
        return bool(adapter.is_ready()), ""
    except NotImplementedError as e:
        return None, f"not known: {e}" if str(e) else "not known: make_wrapper / is_ready are not written yet (local AI)"
    except Exception as e:                              # noqa: BLE001 - the service's own client may fail any way
        return False, f"{type(e).__name__}: {e}"


def status(project, station: str) -> dict:
    state = _read_state(project)
    out = []
    for found in _services(project, station):
        section = found["section"]
        try:
            adapter = _adapter(found)
            exe = str(adapter.exe) if adapter.exe else ""
            ready, why = _ready(adapter)
        except Exception as e:                          # noqa: BLE001
            exe, ready, why = str(section.get("exe") or ""), False, f"{type(e).__name__}: {e}"
        mine = state.get(found["via"]) or {}
        running = bool(mine) and _alive(int(mine.get("pid", 0)))
        out.append({"via": found["via"], "class": f"{found['build'].__module__}:{found['build'].__name__}",
                    "start": bool(section.get("start", True)), "exe": exe, "exe_found": bool(exe) and Path(exe).is_file(),
                    "start_timeout": section.get("start_timeout", 10.0),
                    "started_here": running, "pid": mine.get("pid") if running else None,
                    "since": mine.get("since") if running else None, "ready": ready, "why": why})
    return {"station": station, "services": out}


def start(project, station: str, via: str) -> dict:
    found = next((f for f in _services(project, station) if f["via"] == via), None)
    if found is None:
        raise ValueError(f"{station}: no HttpCom service on via {via!r}")
    adapter = _adapter(found)
    state = _read_state(project)
    mine = state.get(via) or {}
    if mine and _alive(int(mine.get("pid", 0))):
        return {**status(project, station), "message": f"already started here (pid {mine['pid']})"}
    ready, _ = _ready(adapter)
    if ready:
        return {**status(project, station), "message": "the service answers already: not started again"}
    exe = adapter.exe
    if exe is None or not Path(exe).is_file():
        raise ValueError(f"[{via}] exe not found: {exe or 'none'} (put it in the package's service folder or give exe)")
    kw: dict = {"cwd": str(Path(exe).parent), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    process = subprocess.Popen([str(exe)], **kw)
    state[via] = {"pid": process.pid, "exe": str(exe), "since": time.time()}
    _write_state(project, state)
    deadline = time.monotonic() + float(found["section"].get("start_timeout", 10.0))
    answer = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            state.pop(via, None)
            _write_state(project, state)
            raise ValueError(f"{Path(exe).name} ended at start (exit code {process.returncode})")
        answer, _ = _ready(adapter)
        if answer is not False:                         # True, or not known (is_ready not written)
            break
        time.sleep(0.3)
    message = ("started; it answers" if answer else "started (whether it answers is not known yet)" if answer is None
               else "started, but it does not answer yet")
    return {**status(project, station), "message": message}


def stop(project, station: str, via: str) -> dict:
    state = _read_state(project)
    mine = state.get(via) or {}
    pid = int(mine.get("pid", 0))
    if not mine or not _alive(pid):
        state.pop(via, None)
        _write_state(project, state)
        return {**status(project, station), "message": "nothing started here to stop"}
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T"], capture_output=True)
        deadline = time.monotonic() + 5
        while _alive(pid) and time.monotonic() < deadline:
            time.sleep(0.2)
        if _alive(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(pid, signal.SIGTERM) if hasattr(os, "killpg") else os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 5
        while _alive(pid) and time.monotonic() < deadline:
            time.sleep(0.2)
        if _alive(pid):
            os.killpg(pid, signal.SIGKILL)
    state.pop(via, None)
    _write_state(project, state)
    return {**status(project, station), "message": "stopped"}


def main(argv=None) -> int:
    from asl_testing.ui.project import Project
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--station", required=True)
    ap.add_argument("op", choices=("status", "start", "stop"))
    ap.add_argument("--via", default="httpcom")
    args = ap.parse_args(argv)
    project = Project(Path(args.root))
    sys.path[:0] = [str(project.root)]
    try:
        if args.op == "status":
            out = status(project, args.station)
        elif args.op == "start":
            out = start(project, args.station, args.via)
        else:
            out = stop(project, args.station, args.via)
    except Exception as e:                              # noqa: BLE001
        out = {"error": f"{type(e).__name__}: {e}" if not isinstance(e, ValueError) else str(e)}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
