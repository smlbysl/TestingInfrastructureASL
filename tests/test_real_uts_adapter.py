"""RealUtsAdapter: open order (wrapper, start, INI, config), with the TODO parts replaced by a fake."""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from asl_testing import Channel, ChannelSet
from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.uts.real import RealUtsAdapter
from asl_testing.bench.station import Station


class Ch(ChannelSet):
    A = Channel("rs422.a")
    B = Channel("ethernet.b")


LINES = {Ch.A: {"protocol": "rs422", "interface": 0, "config": {"baudRate": 115200, "parity": "none"}},
         Ch.B: {"protocol": "ethernet", "interface": 1}}


class Fake(RealUtsAdapter):
    """The TODO parts: a UTS that answers when `up`, an INI of one line per channel, a config table."""
    def __init__(self, lines, up=True, **settings):
        super().__init__(lines, **settings)
        self.up = up
        self.configs = {("serials", 0): {"baudRate": 9600, "parity": "none"}}
        self.writes = []

    def make_wrapper(self):
        return object()

    def is_ready(self):
        if self._process is not None and self._process.poll() is None:
            return True
        return self.up

    def ini_text(self, current):
        return "".join(f"{ch.name}={line['protocol']}:{line['interface']}\n" for ch, line in self.lines.items())

    def read_config(self, path, interface):
        return dict(self.configs.get((path, interface), {}))

    def write_config(self, path, interface, settings):
        self.writes.append((path, interface, settings))
        self.configs.setdefault((path, interface), {}).update(settings)

    def post(self, path, interface, body, timeout):
        return {}

    def get(self, path, interface, timeout):
        return {"messages": [], "isBufferOverflow": False}


class RealUtsAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ini = self.tmp / "uts.ini"
        self.exe = self.tmp / "uts.py"                       # a long running "exe": python sleeps
        self.exe.write_text("import time\ntime.sleep(30)\n")

    def adapter(self, **kw):
        kw.setdefault("ini", self.ini)
        kw.setdefault("exe", None)
        return Fake(LINES, **kw)

    def test_only_the_differing_config_keys_are_written(self):
        a = self.adapter()
        self.ini.write_text(a.ini_text(""))
        with self.assertLogs("asl_testing.adapter.uts.adapter", "INFO") as logs:
            a.connect()
        self.assertEqual(a.writes, [("serials", 0, {"baudRate": 115200})])
        self.assertTrue(any("baudRate 9600 -> 115200" in line for line in logs.output))
        a.writes.clear()
        a.connect()                                         # right already: nothing written
        self.assertEqual(a.writes, [])

    def test_ini_up_to_date_is_not_touched(self):
        a = self.adapter()
        self.ini.write_text(a.ini_text(""))
        before = self.ini.stat().st_mtime_ns
        a.connect()
        self.assertEqual(self.ini.stat().st_mtime_ns, before)

    def test_ini_differs_while_uts_runs_from_outside_is_an_error(self):
        self.ini.write_text("old\n")
        with self.assertRaises(AdapterError) as raised:
            self.adapter().connect()
        self.assertIn("not started by the adapter", str(raised.exception))
        self.assertEqual(self.ini.read_text(), "old\n")

    def test_not_answering_and_no_exe_is_an_error(self):
        with self.assertRaises(AdapterError):
            self.adapter(up=False).connect()
        with self.assertRaises(AdapterError):
            self.adapter(up=False, start=False).connect()

    def test_starts_the_exe_writes_the_ini_and_stops_at_close_if_asked(self):
        self.ini.write_text("old\n")
        a = Fake(LINES, up=False, ini=self.ini, exe=Path(sys.executable), stop_at_close=True)
        a.start_service = self._start_python(a)
        a.connect()
        self.assertEqual(self.ini.read_text(), a.ini_text(""))
        self.assertIsNotNone(a._process)
        a.disconnect()
        self.assertIsNone(a._process)

    def _start_python(self, a):
        """start_service with the sleeping python script as the exe."""
        import subprocess

        def start():
            if a._process is not None and a._process.poll() is None:
                return
            a._process = subprocess.Popen([sys.executable, str(self.exe)])
        return start

    def test_station_builds_it_and_resolves_paths(self):
        st = self.tmp / "desk.toml"
        st.write_text(textwrap.dedent('''
            [interfaces]
            "rs422.a" = { via = "httpcom", protocol = "rs422", interface = 0 }
            [httpcom]
            ini = "uts/HttpCom.ini"
            stop_at_close = true
            [httpcom.client]
            address = "127.0.0.1"
        '''))
        [uts] = Station.load(st).adapters(Ch).adapters
        self.assertIsInstance(uts, RealUtsAdapter)
        self.assertEqual(uts.ini, (self.tmp / "uts" / "HttpCom.ini").resolve())
        self.assertEqual(uts.client, {"address": "127.0.0.1"})
        self.assertTrue(uts.stop_at_close)


if __name__ == "__main__":
    unittest.main()
