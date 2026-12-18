"""Measurement for asl-ui: the signals of a run's traffic.csv over time (services/monitor Recorder).

Run by the asl-ui server in a separate process, so the project code never runs inside the server:

    python -m asl_testing.ui.measure --root R --run RUN_DIR < request.json

request.json: {"signals": [[stream id, path], ...], "points": 300}. The answer is one JSON line:
{"streams": [{id, direction, name, channel, signature, count, fields: [{path, plot}]}],
 "t0", "t1", "series": {"<stream id>|<path>": [value or null, ...]}}: every series on the same time grid of
`points` steps from the first to the last packet, each step holding the latest value (null before the first one).
"""

__author__ = "İsmail Baysal"

import argparse
import bisect
import importlib
import json
import sys
from pathlib import Path

from asl_testing.ui.decode import _import_neighbours
from asl_testing.ui.project import Project


def project_bases(settings: dict) -> list:
    for name in settings.get("messages", []) or []:
        importlib.import_module(name)
    bases = []
    for spec in settings.get("projects", []) or []:
        module, _, attr = spec.partition(":")
        _import_neighbours(module)
        bases.append(getattr(importlib.import_module(module), attr))
    return bases


def measure(recorder, signals: list, points: int) -> dict:
    streams = []
    for s in recorder.message_list():
        try:
            fields = [{"path": f["path"], "plot": f["plot"]} for f in recorder.fields(s["id"])]
        except Exception:                               # noqa: BLE001
            fields = []
        streams.append({**s, "fields": fields})
    t0 = recorder.t0()
    t1 = max((st.times[-1] for st in recorder.streams.values() if st.times), default=t0)
    series = {}
    if t0 is not None:
        points = max(2, min(int(points or 300), 2000))
        grid = [t0 + (t1 - t0) * i / (points - 1) for i in range(points)]
        for stream_id, path in signals:
            key = f"{stream_id}|{path}"
            try:
                times, values, _ = recorder.series(stream_id, path)
            except (KeyError, Exception):               # noqa: BLE001
                series[key] = None
                continue
            out = []
            for t in grid:
                i = bisect.bisect_right(times, t) - 1
                v = values[i] if i >= 0 else None
                out.append(v if isinstance(v, (int, float)) and not isinstance(v, bool) else None)
            series[key] = out
    return {"streams": streams, "t0": t0, "t1": t1, "series": series}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--run", required=True)
    args = ap.parse_args(argv)
    project = Project(args.root)
    sys.path[:0] = [str(project.root)]
    request = json.load(sys.stdin)
    from asl_testing.services.monitor.recorder import Recorder
    recorder = Recorder(project_bases(project.settings))
    traffic = Path(args.run) / "traffic.csv"
    if traffic.is_file():
        recorder.load_csv(traffic.read_text(encoding="utf-8", errors="replace"), traffic.parent.name)
    print(json.dumps(measure(recorder, request.get("signals") or [], request.get("points") or 300),
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
