"""Collection for asl-ui: `pytest --collect-only -p asl_testing.ui.collect` writes the tests as JSON.

The file is ASL_UI_COLLECT (a path the server gives). Each test: node id, file, class, name, line,
test case id, phase and the @spec fields. Nothing is run and no bench is opened.
"""

__author__ = "İsmail Baysal"

import json
import os

from asl_testing.testing.spec import spec_of


def pytest_collection_finish(session):
    out = os.environ.get("ASL_UI_COLLECT")
    if not out:
        return
    from asl_testing.pytest_plugin import _TC_ID, _phase_of
    tests = []
    for item in session.items:
        obj = getattr(item, "obj", None)
        info = spec_of(obj)
        cls = getattr(item, "cls", None)
        try:
            line = item.location[1] + 1 if item.location[1] is not None else None
        except Exception:
            line = None
        tests.append({
            "id": item.nodeid,
            "file": str(item.path.relative_to(session.config.rootpath)).replace(os.sep, "/")
            if item.path.is_relative_to(session.config.rootpath) else str(item.path),
            "class": cls.__name__ if cls is not None else "",
            "name": item.name,
            "line": line,
            "tc_id": item.stash.get(_TC_ID, "") or item.nodeid,
            "phase": _phase_of(item) or "",
            "spec": info.as_dict() if info is not None else None,
            "markers": sorted({m.name for m in item.iter_markers()} - {"parametrize", "usefixtures"}),
        })
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tests, f, ensure_ascii=False)
