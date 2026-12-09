"""Gerçek HttpCom yokken aracı denemek için yerine geçenler (yalnızca test_station_tool.py kullanır)."""

from asl_testing.station import Service


class StandInService(Service):
    """Servis: çalışıyor mu bir bayrak; başlat / durdur sayılır."""
    up = False
    calls: list = []

    def running(self):
        return StandInService.up

    def start(self):
        StandInService.calls.append("start")
        StandInService.up = True

    def stop(self):
        StandInService.calls.append("stop")
        StandInService.up = False


class StandInClient:
    """HttpClient'ın config metotları: (status, header, json) döner."""
    configs: dict = {}

    def __init__(self):
        self.protocol = None

    def set_protocol_type(self, path):
        self.protocol = path

    def get_config(self, interface):
        return 200, {}, {"statusInfo": {"status": "OK", "code": 200}, **self.configs.get((self.protocol, interface), {})}

    def post_configure_post_message(self, interface, body):
        self.configs.setdefault((self.protocol, interface), {}).update(body)
        return 200, {}, {"statusInfo": {"status": "OK", "code": 200}}


def make_client(settings):
    return StandInClient()
