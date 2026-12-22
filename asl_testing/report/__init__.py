"""The report of a run and what goes to the requirements tool.

    record.py      while the tests run: results.jsonl in the run folder (steps, checks, rule violations, log lines)
    procedure.py   reads the test files, nothing runs: test cases, their steps and expected results
    match.py       puts a run on the procedure: PASS / FAIL / NOT RUN of every test case and step
    html.py        report.html: summary, tests, requirements, rules, the log of a test with its packets
    doors.py       the CSV files for DOORS
    docx.py        the test procedure (or, with a run, the test report) as a Word document
    __main__.py    asl-report

report.html, the CSV files and the document are made from the files of the run folder and from the test files, so they
can be made again at any time, also for an old run.
"""

__author__ = "İsmail Baysal"
