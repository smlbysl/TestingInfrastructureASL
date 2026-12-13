"""One asl-ui per project.

A running server leaves a small note in the temp folder (not in the project): its pid, address and project
root. A second start for the same project finds the note, checks that the server answers, opens the page
and exits instead of starting another server.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import tempfile
import urllib.request
from pathlib import Path
from typing import Optional

from asl_testing.ui.runs import pid_alive

FOLDER = Path(tempfile.gettempdir()) / "asl-ui"


def note_path(root: Path) -> Path:
    key = hashlib.sha1(str(Path(root).resolve()).lower().encode("utf-8")).hexdigest()[:16]
    return FOLDER / f"{key}.json"


def running(root: Path) -> Optional[dict]:
    """The note of the server that serves this project now, or None (a stale note is removed)."""
    path = note_path(root)
    try:
        note = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if pid_alive(note.get("pid")) and _answers(note, root):
        return note
    try:
        path.unlink()
    except OSError:
        pass
    return None


def _answers(note: dict, root: Path) -> bool:
    url = f"http://{note.get('local', '127.0.0.1')}:{note.get('port')}/api/project"
    request = urllib.request.Request(url, headers={"X-ASL-Token": note.get("token", "")})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # never through a proxy
        with opener.open(request, timeout=2) as answer:
            info = json.loads(answer.read().decode("utf-8"))
    except Exception:                                   # noqa: BLE001 - anything else means: not ours
        return False
    return Path(info.get("root", "")).resolve() == Path(root).resolve()


def write(root: Path, port: int, local: str, url: str, token: str) -> Path:
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = note_path(root)
    data = {"pid": os.getpid(), "port": port, "local": local, "url": url, "token": token, "root": str(root)}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)
    return path


def remove(root: Path) -> None:
    """Removes the note if it is this process's."""
    path = note_path(root)
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("pid") == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        pass


def port_free(host: str, port: int) -> bool:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True
