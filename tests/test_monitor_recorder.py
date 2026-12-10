"""Monitor recorder: packets per stream are bounded; indexes go on across the drop."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing.services.monitor.recorder import Recorder
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut


class RecorderCapacityTests(unittest.TestCase):
    def test_oldest_are_dropped_and_series_index_goes_on(self):
        recorder = Recorder([ProjectBase], capacity=10)
        image = bytes(comut(2, 1, 0x20))
        for i in range(25):
            recorder._add(("RX", "comut", "c", "0x20"), comut, float(i), image)
        stream = next(iter(recorder.streams.values()))
        self.assertLessEqual(len(stream.times), 10)
        self.assertEqual(stream.dropped + len(stream.times), 25)
        path = recorder.fields(stream.id)[0]["path"]
        times, values, nxt = recorder.series(stream.id, path, since_index=20)
        self.assertEqual((times, nxt), ([20.0, 21.0, 22.0, 23.0, 24.0], 25))
        times, _, nxt = recorder.series(stream.id, path, since_index=0)      # dropped ones are gone
        self.assertEqual((times[0], nxt), (float(stream.dropped), 25))
        self.assertEqual(recorder.message_list()[0]["dropped"], stream.dropped)


if __name__ == "__main__":
    unittest.main()
