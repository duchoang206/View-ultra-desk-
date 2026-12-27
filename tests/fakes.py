"""Shared test doubles."""

import io
import socket

from PIL import Image


def _tiny_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 20), (200, 30, 30)).save(buf, "JPEG")
    return buf.getvalue()


TINY_JPEG = _tiny_jpeg()


class FakeCapturer:
    def __init__(self):
        self.monitor = {"left": 0, "top": 0, "width": 320, "height": 200}
        self.quality = "medium"
        self.n = 0

    def grab(self):
        self.n += 1
        return TINY_JPEG + bytes([self.n % 256])  # trailing byte makes every frame differ

    def set_quality(self, name):
        self.quality = name


class Recorder:
    def __init__(self):
        self.msgs = []

    def handle(self, msg):
        self.msgs.append(msg)

    def release_all(self):
        pass


class FakeBackend:
    def __init__(self):
        self.calls = []

    def move(self, x, y):
        self.calls.append(("move", x, y))

    def button(self, name, down):
        self.calls.append(("button", name, down))

    def scroll(self, dy):
        self.calls.append(("scroll", dy))

    def key(self, spec, down):
        self.calls.append(("key", spec, down))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
