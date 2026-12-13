"""`asl-ui init`: writes the files that start the interface without typing a command.

- ``asl-ui.bat``  (Windows, double click): finds the project's virtual environment and opens the interface.
- ``asl-ui.sh``   (Linux / macOS / server): the same for a shell.
- ``.vscode/tasks.json``: a task "ASL: open interface" that uses the Python interpreter chosen in VS Code.

Existing files are never overwritten; a task with the same label already in tasks.json is left as it is.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

TASK_LABEL = "ASL: Arayüzü aç / Open interface"

# Virtual environment folders looked for, next to the project and one folder up (a project inside a repository).
VENVS = (".venv", "venv", "env", r"..\.venv", r"..\venv")

BAT = r"""@echo off
rem asl-ui: double click to open the test interface. Closing this window stops it.
rem asl-ui: arayuzu acmak icin cift tikla. Bu pencereyi kapatmak arayuzu durdurur.
title asl-ui
setlocal
cd /d "%~dp0"
set "PY="
for %%V in ({venvs}) do if not defined PY if exist "%%~V\Scripts\python.exe" set "PY=%%~V\Scripts\python.exe"
if not defined PY set "PY=python"
rem station_apply = true: set up the default station first (HttpCom, INI, config, power); nothing if ready
"%PY%" -m asl_testing.cli station apply --auto
"%PY%" -m asl_testing.ui --root "%~dp0." --open %*
if errorlevel 1 pause
"""

SH = """#!/bin/sh
# asl-ui: opens the test interface. Ctrl+C stops it.
cd "$(dirname "$0")" || exit 1
PY=python3
for v in {venvs}; do
  if [ -x "$v/bin/python" ]; then PY="$v/bin/python"; break; fi
done
# station_apply = true: set up the default station first (HttpCom, INI, config, power); nothing if ready
"$PY" -m asl_testing.cli station apply --auto
exec "$PY" -m asl_testing.ui --root "$(pwd)" --open "$@"
"""


def task(root: Path, vscode_dir: Path) -> dict:
    rel = os.path.relpath(root, vscode_dir.parent)
    folder = "${workspaceFolder}" if rel == "." else "${workspaceFolder}/" + Path(rel).as_posix()
    return {
        "label": TASK_LABEL,
        "detail": "asl-ui: python -m asl_testing.ui (Simple Browser: Ctrl+Shift+P > Simple Browser: Show)",
        "type": "process",
        "command": "${command:python.interpreterPath}",
        "args": ["-m", "asl_testing.ui", "--root", folder, "--open"],
        "isBackground": True,
        "problemMatcher": [],
        "presentation": {"reveal": "silent", "panel": "dedicated", "clear": True},
    }


def init(root: Path, vscode_dir: Path | None = None) -> list:
    """Writes the start files; returns lines "wrote ..." / "kept ..." for the user."""
    root = Path(root).resolve()
    vscode_dir = Path(vscode_dir).resolve() if vscode_dir else root / ".vscode"
    lines = []

    bat = root / "asl-ui.bat"
    if bat.exists():
        lines.append(f"kept   {bat} (already there)")
    else:
        text = BAT.replace("{venvs}", " ".join(f'"{v}"' for v in VENVS))
        bat.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))
        lines.append(f"wrote  {bat}")

    sh = root / "asl-ui.sh"
    if sh.exists():
        lines.append(f"kept   {sh} (already there)")
    else:
        sh.write_text(SH.replace("{venvs}", " ".join(v.replace("\\", "/") for v in VENVS)), encoding="utf-8",
                      newline="\n")
        sh.chmod(0o755)
        lines.append(f"wrote  {sh}")

    tasks = vscode_dir / "tasks.json"
    entry = task(root, vscode_dir)
    if not tasks.exists():
        vscode_dir.mkdir(parents=True, exist_ok=True)
        tasks.write_text(json.dumps({"version": "2.0.0", "tasks": [entry]}, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
        lines.append(f"wrote  {tasks}")
        return lines
    try:
        data = json.loads(tasks.read_text(encoding="utf-8"))
    except ValueError:                                  # comments (JSONC): do not touch the user's file
        lines.append(f"kept   {tasks}: it has comments, add this task by hand:\n"
                     + json.dumps(entry, indent=2, ensure_ascii=False))
        return lines
    if any(t.get("label") == TASK_LABEL for t in data.get("tasks", [])):
        lines.append(f"kept   {tasks} (the task is already there)")
        return lines
    data.setdefault("version", "2.0.0")
    data.setdefault("tasks", []).append(entry)
    tasks.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines.append(f"added  task to {tasks}")
    return lines
