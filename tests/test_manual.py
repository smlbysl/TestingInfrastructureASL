"""The manuals of docs/kilavuz: built from tools/manual, and their python examples are right.

Every python block compiles and imports only names that exist; the blocks marked "python run" are test files and run
on stations/sim.toml with the fixtures of the example project.
"""

__author__ = "İsmail Baysal"

import ast
import importlib
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "manual"
_spec = importlib.util.spec_from_file_location("manual_build", SOURCE / "build.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


def python_blocks(name: str) -> list:
    """(line number, "run" or "", code) of the python blocks of a manual."""
    text = (SOURCE / f"{name}.md").read_text(encoding="utf-8")
    return [(text[:m.start()].count("\n") + 1, m.group(1).strip(), m.group(2))
            for m in re.finditer(r"^```python([^\n]*)\n(.*?)^```$", text, re.M | re.S)]


@pytest.mark.parametrize("name", build.MANUALS)
def test_pages_are_built_from_the_sources(name):
    page = (build.OUT / build.MANUALS[name]).read_text(encoding="utf-8")
    assert page == build.render(name), "run: python tools/manual/build.py"


@pytest.mark.parametrize("name", build.MANUALS)
def test_links_go_to_a_section(name):
    page = build.render(name)
    ids = set(re.findall(r'\bid="([^"]+)"', page))
    assert [t for t in re.findall(r'href="#([^"]+)"', page.split("<script>")[0]) if t not in ids] == []


@pytest.mark.parametrize("name", build.MANUALS)
def test_examples_compile_and_import_what_exists(name):
    wrong = []
    for line, _, code in python_blocks(name):
        for node in ast.walk(ast.parse(code, f"{name}.md:{line}")):
            if isinstance(node, ast.ImportFrom) and node.module.split(".")[0] in ("asl_testing", "projects"):
                module = importlib.import_module(node.module)
                wrong += [f"{name}.md:{line} {node.module}.{a.name}" for a in node.names
                          if a.name != "*" and not hasattr(module, a.name)
                          and importlib.util.find_spec(f"{node.module}.{a.name}") is None]
    assert wrong == []


def test_examples_run(tmp_path):
    (tmp_path / "conftest.py").write_text("from projects.example_project.tests.conftest import *  # noqa\n")
    count = 0
    for line, mark, code in python_blocks("kod"):
        if mark == "run":
            (tmp_path / f"test_line_{line}.py").write_text(code, encoding="utf-8")
            count += 1
    env = {**os.environ, "PYTHONPATH": str(ROOT), "ASL_LOG_DIR": str(tmp_path / "logs"), "PYTHONUTF8": "1"}
    env.pop("ASL_STATION", None)
    (tmp_path / "stations").mkdir()
    (tmp_path / "stations" / "sim.toml").write_bytes((ROOT / "stations" / "sim.toml").read_bytes())
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rP", "-p", "asl_testing.testing.pytest_plugin",
                          "--rootdir", str(tmp_path), str(tmp_path)],
                         cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert run.returncode == 0, run.stdout[-6000:] + run.stderr[-2000:]
    assert count > 10
    broken = [line for line in run.stdout.splitlines() if " failed on " in line]        # a rule that checks nothing
    assert broken == []
