"""HttpComAdapter: config and filters by channel or message, and what an adapter without them does."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import (Adapter, AdapterError, ChannelSet, EthernetChannel, EthernetConfig, FakeHttpComAdapter,
                         Mil1553Channel, Mil1553Config, Polled, Rs422Channel, Rs422Config, HttpComAdapter)
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka, comut
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class ConfigAndFilterTests(CommTestCase):
    def test_config_by_channel_or_message(self):
        status = comut(DEST, SRC, 0x20)
        self.comm.adapter.set_config(status, baudRate=115200)
        self.assertEqual(self.comm.adapter.get_config(MyChannels.CONTROL), {"baudRate": 115200})
        self.assertEqual(self.adapter.written[("serials", 0)], {"baudRate": 115200})     # the HttpCom path

    def test_add_filter_once_and_after_the_envelope(self):
        status = comut(DEST, SRC, 0x20)
        diag = bambaşka(0x07, SRC, 0x40)
        self.comm.adapter.add_filter(status)
        self.comm.adapter.add_filter(status)                                   # second time: no change
        self.comm.adapter.add_filter(diag)
        kind, groups = self.comm.adapter.get_filter(status)
        self.assertEqual((kind, len(groups)), ("INCLUSIVE", 1))
        self.assertEqual(groups[0][0], (4, 1))                                 # destinationId at byte 4
        kind, groups = self.comm.adapter.get_filter(MyChannels.DIAG)
        self.assertEqual(groups[0][0], (8, 7))                                 # after the 8-byte header

    def test_remove_and_clear_filter(self):
        status = comut(DEST, SRC, 0x20)
        other = comut(DEST, SRC, 0x22)
        self.comm.adapter.add_filter(status)
        self.comm.adapter.add_filter(other)
        self.comm.adapter.remove_filter(status)
        self.assertEqual(len(self.comm.adapter.get_filter(status)[1]), 1)
        self.comm.adapter.remove_filter(other)
        self.assertEqual(self.comm.adapter.get_filter(status), ("NONE", []))  # no group left: no filter
        self.comm.adapter.add_filter(status)
        self.comm.adapter.clear_filter(MyChannels.CONTROL)
        self.assertEqual(self.comm.adapter.get_filter(status), ("NONE", []))

    def test_set_filter_writes_the_whole_filter(self):
        self.comm.adapter.set_filter(MyChannels.CONTROL, [[(4, 2)]])
        self.assertEqual(self.comm.adapter.get_filter(MyChannels.CONTROL), ("INCLUSIVE", [[(4, 2)]]))


class ConfiguredChannels(ChannelSet):
    DIAG = EthernetChannel(1)
    CONTROL = Rs422Channel(0)
    BUS = Mil1553Channel(1)
    PLAIN = EthernetChannel(2)                                                 # no config: HttpCom keeps its own


CONFIGS = {ConfiguredChannels.DIAG: EthernetConfig(buffersize=2000),
           ConfiguredChannels.CONTROL: Rs422Config(baudRate=460800),
           ConfiguredChannels.BUS: Mil1553Config(mode="RT")}


class ChannelConfigTests(unittest.TestCase):
    def setUp(self):
        self.httpcom = FakeHttpComAdapter(channels=ConfiguredChannels, configs=CONFIGS, manual=True)

    def test_open_writes_the_config_of_each_channel(self):
        self.httpcom.open(sink=None)
        self.addCleanup(self.httpcom.close)
        self.assertEqual(self.httpcom.written[("ethernet", 1)],
                         {"buffersize": 2000, "overwriteEnabled": False, "timeoutAsMs": 10,
                          "interfaceType": "UDP", "maxMessageSize": 1024})
        self.assertEqual(self.httpcom.written[("serials", 0)]["baudRate"], 460800)
        self.assertEqual(self.httpcom.written[("mil1553", 1)]["mode"], "RT")
        self.assertNotIn(("ethernet", 2), self.httpcom.written)

    def test_config_of_a_channel_that_is_not_read_is_refused(self):
        httpcom = FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG], configs=CONFIGS, manual=True)
        with self.assertRaises(ValueError):
            httpcom.open(sink=None)

    def test_overwrite_is_off_by_default(self):
        self.assertFalse(EthernetConfig().overwriteEnabled)
        self.assertFalse(Rs422Config().overwriteEnabled)

    def test_set_config_object_and_keys_and_read_back_typed(self):
        self.httpcom.set_config(ConfiguredChannels.PLAIN, EthernetConfig(timeoutAsMs=20), buffersize=500)
        read = EthernetConfig.from_body(self.httpcom.get_config(ConfiguredChannels.PLAIN))
        self.assertEqual((read.timeoutAsMs, read.buffersize), (20, 500))

    def test_from_body_ignores_unknown_keys(self):
        self.assertEqual(EthernetConfig.from_body({"buffersize": 5, "other": 1}).buffersize, 5)

    def test_config_of_another_protocol_is_refused(self):
        with self.assertRaises(TypeError):
            self.httpcom.set_config(ConfiguredChannels.DIAG, Rs422Config())


class StuckConfig(FakeHttpComAdapter):
    """HttpCom that does not take buffersize (it reports 100 whatever is written) and answers numbers as text."""

    def read_config(self, path, interface):
        read = {k: str(v) for k, v in super().read_config(path, interface).items()}
        if "buffersize" in read:
            read["buffersize"] = "100"
        return read


class ConfigCheckTests(unittest.TestCase):
    def test_apply_reads_back_and_reports_what_did_not_take(self):
        configs = {ConfiguredChannels.DIAG: EthernetConfig(buffersize=2000)}
        ok = FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG], configs=configs, manual=True)
        ok.open(sink=None)                                      # written and read back the same
        ok.close()
        stuck = StuckConfig(channels=[ConfiguredChannels.DIAG], configs=configs, manual=True)
        with self.assertRaises(AdapterError) as ctx:
            stuck.open(sink=None)
        self.assertIn("buffersize: expected 2000, HttpCom has '100'", str(ctx.exception))
        self.assertNotIn("timeoutAsMs", str(ctx.exception))     # "10" read back as text equals 10

    def test_verify_does_not_write(self):
        configs = {ConfiguredChannels.DIAG: EthernetConfig(buffersize=2000)}
        httpcom = FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG], configs=configs, manual=True,
                                     config_check="verify")
        with self.assertRaises(AdapterError) as ctx:
            httpcom.open(sink=None)
        self.assertIn("<missing>", str(ctx.exception))
        self.assertFalse(any(httpcom.written.values()))          # nothing written
        with self.assertRaises(ValueError):
            FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG], config_check="maybe")

    def test_config_and_filter_of_a_test_go_back(self):
        configs = {ConfiguredChannels.DIAG: EthernetConfig(buffersize=2000)}
        httpcom = FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG, ConfiguredChannels.CONTROL],
                                     configs=configs, manual=True)
        httpcom.open(sink=None)
        self.addCleanup(httpcom.close)
        httpcom.set_filter(ConfiguredChannels.CONTROL, [[(4, 1)]])     # the bench's filter, before the test
        httpcom.begin_test()
        httpcom.set_config(ConfiguredChannels.DIAG, buffersize=50, timeoutAsMs=99)
        httpcom.set_config(ConfiguredChannels.DIAG, buffersize=60)
        httpcom.set_filter(ConfiguredChannels.CONTROL, [[(4, 2)]])
        httpcom.set_filter(ConfiguredChannels.DIAG, [[(8, 7)]])
        httpcom.end_test()
        self.assertEqual((httpcom.written[("ethernet", 1)]["buffersize"], httpcom.written[("ethernet", 1)]["timeoutAsMs"]),
                         (2000, 10))
        self.assertEqual(httpcom.get_filter(ConfiguredChannels.CONTROL), ("INCLUSIVE", [[(4, 1)]]))
        self.assertEqual(httpcom.get_filter(ConfiguredChannels.DIAG), ("NONE", []))


class InitModeTests(unittest.TestCase):
    def test_open_waits_while_httpcom_answers_503(self):
        class Starting(FakeHttpComAdapter):
            answers = [503, 503, 200]

            def delete_messages(self, path, interface, timeout=0.0):
                status = self.answers.pop(0) if self.answers else 200
                if status == 503:
                    raise AdapterError("INIT", status=503)
                return super().delete_messages(path, interface, timeout)

        httpcom = Starting(channels=[ConfiguredChannels.DIAG], manual=True, ready_timeout=5)
        httpcom.open(sink=None)
        httpcom.close()
        self.assertEqual(Starting.answers, [])


class StationConfigTests(unittest.TestCase):
    def test_configs_of_the_station_file_match_the_protocols(self):
        from asl_testing.station import Station
        station = Station.load("lab1")
        configs = station.httpcom_configs(MyChannels.all())
        self.assertEqual(configs[MyChannels.DIAG].maxMessageSize, 1500)
        self.assertEqual(type(configs[MyChannels.CONTROL]).__name__, "Rs422Config")
        httpcom = FakeHttpComAdapter(channels=MyChannels, configs=configs, manual=True)
        httpcom.open(sink=None)
        self.addCleanup(httpcom.close)
        self.assertEqual(httpcom.written[("ethernet", 1)]["buffersize"], 2000)


class AdapterWithoutRequestsTests(unittest.TestCase):
    def test_adapter_without_config_and_filters(self):
        class BytesOnly(Adapter):
            def send(self, channel, wire):
                pass

            def receive(self, channel):
                return Polled([])

        with self.assertRaises(AdapterError):
            BytesOnly().add_filter(comut(DEST, SRC, 0x20))
        with self.assertRaises(AdapterError):
            BytesOnly().get_config(MyChannels.CONTROL)

    def test_httpcom_request_not_written_yet(self):
        class OnlyMessages(HttpComAdapter):
            def post(self, path, interface, body, timeout):
                return {}

            def get(self, path, interface, timeout):
                return {}

            def delete_messages(self, path, interface, timeout):
                return {}

        with self.assertRaises(NotImplementedError):
            OnlyMessages().get_config(MyChannels.CONTROL)

    def test_open_clears_the_receive_buffers(self):
        adapter = FakeHttpComAdapter(channels=[MyChannels.CONTROL], manual=True)
        adapter.inject(MyChannels.CONTROL, b"\x01\x02")               # left from before
        adapter.open(None)
        self.addCleanup(adapter.close)
        self.assertEqual(adapter.receive(MyChannels.CONTROL).received, [])

    def test_fake_is_a_httpcom_adapter(self):
        self.assertIsInstance(FakeHttpComAdapter(), HttpComAdapter)


if __name__ == "__main__":
    unittest.main()
