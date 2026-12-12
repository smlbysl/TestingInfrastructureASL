"""The station check of a run, for the interface (runs in a separate process: it imports project code).

    python -m asl_testing.ui.validate --root PROJECT --stations-dir FOLDER NAME
    -> one JSON line: {"ok": bool, "problems": [...], "channels": [{"key", "link", "name"}]}
"""

import argparse
import json
import sys
from pathlib import Path

from asl_testing.station.errors import StationError
from asl_testing.station.file import Station


def run(root: Path, folder: Path, name: str) -> dict:
    problems, channels = [], []
    try:
        station = Station.load(name, folder, root)
        found = station.channels()
        channels = [{"key": ch.key, "link": ch.link.value, "name": getattr(ch, "name", ch.key)} for ch in found]
        station.check(found)
    except StationError as error:
        text = str(error)
        lines = text.splitlines()
        problems = [line.strip() for line in lines[1:]] if len(lines) > 1 else [text]
    except Exception as error:                          # noqa: BLE001 - project code may fail in any way
        problems = [f"{type(error).__name__}: {error}"]
    return {"ok": not problems, "problems": problems, "channels": channels}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="asl_testing.ui.validate")
    parser.add_argument("--root", required=True)
    parser.add_argument("--stations-dir", required=True)
    parser.add_argument("name")
    args = parser.parse_args(argv)
    result = run(Path(args.root), Path(args.stations_dir), args.name)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
