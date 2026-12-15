"""report.html: the page over report.json (asl_testing/report/html.py); Bench.describe() in the report."""

__author__ = "İsmail Baysal"

import json
import re
import tempfile
import unittest

from asl_testing.report.html import main, write_html
from asl_testing.report.run_report import RunReport


def _run() -> RunReport:
    report = RunReport(tempfile.mkdtemp(), bench="sim", run_name="run")
    folder = report.test_folder("tests/test_a.py::test_b", name="A-TC001")
    (folder / "log.txt").write_text("log", encoding="utf-8")
    trace = [{"kind": "step", "no": 1, "title": "Mod komutu", "requirements": ["SRS-1"]},
             {"kind": "check", "what": "DEV Mode", "result": "fail", "logic": "IS_EQUAL", "expected": "2",
              "actual": "5", "step_no": 1},
             {"kind": "note", "text": "</script><b>x</b>"}]                 # must not end the data block
    report.add_test("tests/test_a.py::test_b", "failed", 0.2, folder=folder, trace=trace,
                    spec={"id": "A-TC001", "title": "Mod", "requirements": ["SRS-1"], "kinds": ["NORMAL"]},
                    message="Failed: A-TC001: 1 check FAILED")
    report.add_test("tests/test_a.py::test_c", "skipped", 0.0, spec={"id": "A-TC002", "requirements": ["SRS-2"]},
                    message="Skipped: no supply")
    report.write()
    return report


class HtmlReportTests(unittest.TestCase):
    def test_page_holds_the_report_json(self):
        report = _run()
        page = write_html(report.folder).read_text(encoding="utf-8")
        block = re.search(r'<script id="asl-data" type="application/json">(.*?)</script>', page, re.S).group(1)
        data = json.loads(block.replace("<\\/", "</"))
        self.assertEqual([t["tc_id"] for t in data["tests"]], ["A-TC001", "A-TC002"])
        self.assertEqual(data["tests"][0]["steps"][0]["checks"][0]["actual"], "5")
        self.assertEqual(data["tests"][0]["folder_files"], ["log.txt", "result.json", "trace.json"])
        self.assertRegex(data["tests"][0]["folder_rel"], r"^A-TC001_\d{6}$")          # links relative to the run
        self.assertIn("report.json", data["files"])
        self.assertNotIn("__ASL_DATA__", page)
        self.assertEqual(page.count("</script>"), 2)                                  # data block + code

    def test_cli_from_report_json_to_another_file(self):
        report = _run()
        out = report.folder / "x.html"
        self.assertEqual(main([str(report.path), "-o", str(out)]), 0)
        self.assertIn('"A-TC002"', out.read_text(encoding="utf-8"))
        self.assertEqual(main([str(report.folder / "none")]), 1)


if __name__ == "__main__":
    unittest.main()


class BenchInfoTests(unittest.TestCase):
    def test_describe_in_the_report(self):
        from benches.demo import DemoBench
        bench = DemoBench().open()
        self.addCleanup(bench.close)
        info = bench.describe()
        self.assertEqual(info["class"], "benches.demo.DemoBench")
        self.assertIn("motor", info["nodes"])
        self.assertTrue(info["channels"] and all(c["adapter"] in info["adapters"] for c in info["channels"]))
        self.assertEqual(info["rules"], ["integrity", "extrabytes", "nounknown", "linkok"])
        report = RunReport(tempfile.mkdtemp(), run_name="run")
        report.bench_info = info
        self.assertEqual(report.as_dict()["run"]["bench_info"]["nodes"], info["nodes"])

    def test_secrets_of_the_station_are_left_out(self):
        from asl_testing.report.bench_info import _public
        self.assertEqual(_public({"url": "http://h", "password": "x", "api_key": "y"}),
                         {"url": "http://h", "password": "***", "api_key": "***"})
