"""asl: the one command of asl_testing (pyproject [project.scripts] asl = "asl_testing.cli:main").

    asl station status|check|apply <name>   station: what differs / set it up (HttpCom, INI, config, power)
    asl ui [init] [--open] ...              web interface of the project (asl_testing/ui)
    asl unittest [unittest arguments]       unittest run + run report, e.g. asl unittest discover -s tests -t .
    asl report <results/run> [-o x.html]    report.html again from a run's report.json
    asl monitor <module:Project> ...        offline monitor page (import CommLogger CSV files)

Tests run with pytest (pytest --station=<name>); settings are in [tool.asl] and the station files
(asl_testing/station/settings.py). Each subcommand is also python -m asl_testing.<module>.
"""

__author__ = "İsmail Baysal"

import sys
from typing import Optional

COMMANDS = {
    "station": ("asl_testing.station.tool", "status | check | apply <station>"),
    "ui": ("asl_testing.ui.server", "web interface ([init] [--open] [--root] ...)"),
    "unittest": ("asl_testing.report.unittest_runner", "unittest run with the run report"),
    "report": ("asl_testing.report.html", "report.html of a run folder"),
    "monitor": ("asl_testing.services.monitor.__main__", "offline monitor page"),
}


def usage() -> str:
    lines = ["usage: asl <command> [arguments]", "", "commands:"]
    lines += [f"  {name:<9} {text}" for name, (_, text) in COMMANDS.items()]
    lines += ["", "tests: pytest --station=<name>  (unittest: ASL_STATION=<name>; asl unittest ...)"]
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> int:
    import importlib
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    name, rest = args[0], args[1:]
    if name not in COMMANDS:
        print(f"asl: unknown command {name!r}\n\n{usage()}", file=sys.stderr)
        return 2
    module = importlib.import_module(COMMANDS[name][0])
    result = module.main(rest)
    return result or 0


if __name__ == "__main__":
    sys.exit(main())
