"""report.html of a run: one self-contained page over report.json (the data stays JSON; the page is its view).

    from asl_testing.html_report import write_html
    write_html("results/2026-12-10_211324")                  # -> results/2026-12-10_211324/report.html

    python -m asl_testing.html_report results/<run>           # again for an older run (or report.json itself)
    python -m asl_testing.html_report results/<run> -o x.html

The pytest plugin writes it at the end of the run, next to report.json (--no-asl-html: not written).

The page (no internet, no server; data inside the file):
    Özet           verdict of the run, PASS / FAIL / ERROR / SKIP counts and rates, requirement coverage,
                   failures by kind (check, rule, precondition, script), groups (file / class), slowest tests
    Testler        filter (verdict, priority, kind) and search (id, title, requirement, message); a test: @spec,
                   steps with their checks (what, logic, expected, actual), rules, trace, files of its folder
    Gereksinimler  requirement -> tests, their verdicts, Normal / Sağlamlık, status; verdict of the requirement
    Ortam          baseline (commit, versions, station, SUT ...), the bench (Bench.describe(): station, channels
                   and their adapters and lines, power, DUT, nodes), skipped tests and why, changed requirements
Links: report.html#test=<tc id>, #tab=req ...
"""

__author__ = "İsmail Baysal"

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Union

TEMPLATE = Path(__file__).with_name("html_report_template.html")
RUN_FILES = ("report.json", "results.jsonl", "trace_matrix.csv", "test.log", "traffic.csv")
_DATA_MARK = "/*__ASL_DATA__*/null"


def write_html(source: Union[str, Path], out: Optional[Union[str, Path]] = None) -> Path:
    """report.html from report.json. source: the run folder or its report.json; out: default next to it."""
    source = Path(source)
    report = source if source.is_file() else source / "report.json"
    folder = report.parent
    data = json.loads(report.read_text(encoding="utf-8"))
    data["files"] = [name for name in RUN_FILES if (folder / name).exists()]
    for test in data.get("tests", []):
        test.update(_folder_files(test.get("folder"), folder))
    target = Path(out) if out else folder / "report.html"
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")      # safe inside <script>
    html = TEMPLATE.read_text(encoding="utf-8").replace(_DATA_MARK, payload, 1)
    target.write_text(html, encoding="utf-8")
    return target


def _folder_files(folder: Optional[str], run_folder: Path) -> dict:
    """Path of a test's folder relative to the run (links of the page) and the files in it."""
    if not folder:
        return {}
    path = Path(folder)
    try:
        rel = path.resolve().relative_to(run_folder.resolve()).as_posix()
    except ValueError:
        rel = path.as_posix()
    files = sorted(p.name for p in path.iterdir() if p.is_file()) if path.is_dir() else []
    return {"folder_rel": rel, "folder_files": files}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m asl_testing.html_report",
                                     description="report.html of a run from its report.json")
    parser.add_argument("source", help="run folder (results/<run>) or its report.json")
    parser.add_argument("-o", "--out", help="html file (default: report.html next to report.json)")
    args = parser.parse_args(argv)
    try:
        path = write_html(args.source, args.out)
    except FileNotFoundError as e:
        print(f"not found: {e.filename}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
