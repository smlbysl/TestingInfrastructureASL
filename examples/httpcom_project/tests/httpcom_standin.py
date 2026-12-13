"""Gerçek HttpCom yerine geçen küçük HTTP sunucusu (yalnızca test_httpcom_loopback.py). Bilinen mesaj
isteklerini cevaplar ve DEV gibi davranır:

    POST   /{path}/{no}/messages    paketi alır; mode_command / data_request ise cevabı tampona koyar
    GET    /{path}/{no}/messages    tamponu verir ve boşaltır
    DELETE /{path}/{no}/messages    tamponu siler ("Messages deleted")

Config / filtre yolları bilinmediği için burada yoktur (gerçek HttpCom'da local AI doğrulayacak).
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from asl_testing import Direction
from dev.messages import data_report, data_request, mode_command, mode_status


def device_answer(packet: bytes):
    """DEV'in cevabı: (protokol yolu, paket) ya da None."""
    tx = {"direction": Direction.TX}
    msg_id = int.from_bytes(packet[8:12], "little")              # başlık: messageId 8..11. bayt
    if msg_id == mode_command._id:
        cmd = mode_command.from_buffer_copy(packet)
        return "serials", mode_status(mode=cmd.mode, error=0, **tx).pack()
    if msg_id == data_request._id:
        req = data_request.from_buffer_copy(packet)
        return "ethernet", data_report(item=req.item, value=req.item * 1000, **tx).pack()
    return None


class StandInHttpCom:
    def __init__(self, port: int):
        self.buffers: dict[tuple[str, int], list] = {}
        self.posts: list[tuple[str, int, bytes]] = []
        self.lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _target(self):
                parts = self.path.strip("/").split("/")
                if len(parts) == 3 and parts[2] == "messages" and parts[1].isdigit():
                    return parts[0], int(parts[1])
                return None

            def _reply(self, status, body):
                raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                target = self._target()
                if target is None:
                    return self._reply(404, {"statusInfo": {"status": "Not Found", "code": 404}})
                with owner.lock:
                    items, owner.buffers[target] = owner.buffers.get(target, []), []
                self._reply(200, {"statusInfo": {"status": "OK", "code": 200}, "messages": items,
                                  "isBufferOverflow": False})

            def do_DELETE(self):
                target = self._target()
                with owner.lock:
                    owner.buffers[target] = []
                self._reply(200, "Messages deleted")

            def do_POST(self):
                target = self._target()
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                packet = bytes(body.get("message", []))
                now = round(time.time() * 1e6)
                with owner.lock:
                    owner.posts.append((target[0], target[1], packet))
                    answer = device_answer(packet)
                    if answer is not None:
                        path, data = answer
                        owner.buffers.setdefault((path, target[1]), []).append(
                            {"message": list(data), "timestamp": now + 100})
                self._reply(200, {"statusInfo": {"status": "OK", "code": 200}, "timestamp": now})

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, name="StandInHttpCom", daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
