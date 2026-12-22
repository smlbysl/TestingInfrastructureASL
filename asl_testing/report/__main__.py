"""asl-report: the report of a run and the files for DOORS.

    asl-report                      the last run: report.html, test_report.docx, doors/*.csv in its folder
    asl-report logs/runs/<run>      that run
    asl-report --procedure          no run needed: test_procedure.docx, doors/test_cases.csv, doors/trace.csv
    asl-report --tests tests/a.py   only the test cases of these files or folders (default: testpaths of pytest)
    asl-report --out FOLDER         write the document and the CSV files there
    asl-report --title "..."        title of the document
"""

__author__ = "İsmail Baysal"

import argparse
import shlex
import sys
from pathlib import Path

from asl_testing.report import docx, doors, html, record
from asl_testing.report.match import CaseResult, StepResult, match
from asl_testing.report.procedure import read_tests
from asl_testing.ui.project import Project


def project_cases(root, tests=None) -> list:
    """The test cases of the project: testpaths / python_files of its pytest settings."""
    project = Project(root)
    ini = project.pytest_ini()

    def words(value, default):
        return (shlex.split(value) if isinstance(value, str) else list(value or [])) or default
    return read_tests(project.root, tests or words(ini.get("testpaths"), ["."]),
                      words(ini.get("python_files"), ["test_*.py", "*_test.py"]))


def last_run(folder: Path) -> Path:
    runs = [p for p in folder.glob("*") if (p / record.FILE).is_file()] if folder.is_dir() else []
    if not runs:
        raise SystemExit(f"asl-report: no run with {record.FILE} in {folder}")
    return max(runs, key=lambda p: (p / record.FILE).stat().st_mtime)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="asl-report", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("run", nargs="?", help="run folder (default: the last one)")
    ap.add_argument("--procedure", action="store_true", help="only the procedure, without results")
    ap.add_argument("--tests", nargs="+", help="test files or folders")
    ap.add_argument("--root", help="project folder (default: found from the current one)")
    ap.add_argument("--out", help="folder of the document and the CSV files")
    ap.add_argument("--title", default="", help="title of the document")
    args = ap.parse_args(argv)
    project = Project(args.root)
    cases = project_cases(project.root, args.tests)
    settings = project.settings.get("doors", {})
    if args.procedure:
        out = Path(args.out) if args.out else project.root / "procedure"
        results = [CaseResult(c, steps=[StepResult(s) for s in c.steps]) for c in cases]
        run, files = None, []
    else:
        run_dir = Path(args.run) if args.run else last_run(project.results)
        out = Path(args.out) if args.out else run_dir
        run, tests = record.read(run_dir)
        run["folder"] = run_dir.resolve().name
        results, unknown = match(cases, tests)
        files = [html.write(run_dir, project.root, cases)]
        for t in unknown:
            print(f"not in the test files read (left out of DOORS and the document): {t['name']}", file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    files += doors.write(out / "doors", results, run, settings.get("columns"), settings.get("encoding", "utf-8-sig"))
    try:
        files.append(docx.write(out / ("test_report.docx" if run else "test_procedure.docx"), results, run, args.title))
    except RuntimeError as e:
        print(f"asl-report: {e}", file=sys.stderr)
    for f in files:
        print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
