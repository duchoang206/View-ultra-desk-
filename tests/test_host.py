import asyncio
import io
import time
import urllib.request

import pytest
from PIL import Image
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from ultraview.host import HostServer
from ultraview.inputctl import InputDispatcher
from ultraview.protocol import decode, encode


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


@pytest.fixture
def host():
    servers = []

    def make(**kw):
        kw.setdefault("capturer_factory", FakeCapturer)
        kw.setdefault("dispatcher_factory", None)
        h = HostServer("123456", port=0, bind="127.0.0.1", **kw)
        h.start()
        servers.append(h)
        return h

    yield make
    for h in servers:
        h.stop()


def url(h):
    return f"ws://127.0.0.1:{h.port}/"


async def auth(h, password="123456"):
    ws = await connect(url(h), compression=None, max_size=2**24)
    await ws.send(encode({"type": "auth", "password": password}))
    reply = decode(await asyncio.wait_for(ws.recv(), 5))
    return ws, reply


async def count_frames(ws, seconds, ack):
    frames = 0
    deadline = time.monotonic() + seconds
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return frames
        try:
            msg = await asyncio.wait_for(ws.recv(), left)
        except asyncio.TimeoutError:
            return frames
        if isinstance(msg, bytes):
            frames += 1
            if ack:
                await ws.send(encode({"type": "ack"}))


def test_auth_ok_then_frame(host):
    h = host()

    async def go():
        ws, reply = await auth(h)
        assert reply == {"type": "auth_ok", "width": 320, "height": 200, "control": False}
        frame = await asyncio.wait_for(ws.recv(), 5)
        assert isinstance(frame, bytes) and frame[:2] == b"\xff\xd8"
        await ws.close()

    asyncio.run(go())


def test_wrong_password(host):
    h = host()

    async def go():
        ws, reply = await auth(h, "000000")
        assert reply == {"type": "auth_fail", "reason": "password"}
        with pytest.raises(ConnectionClosed):
            await asyncio.wait_for(ws.recv(), 5)

    asyncio.run(go())


def test_lockout_after_5_failures(host):
    h = host(lock_seconds=60)

    async def go():
        for _ in range(5):
            ws, reply = await auth(h, "999999")
            assert reply["reason"] == "password"
            await ws.close()
        ws, reply = await auth(h, "123456")
        assert reply == {"type": "auth_fail", "reason": "locked"}

    asyncio.run(go())


def test_second_viewer_busy(host):
    h = host()

    async def go():
        ws1, reply1 = await auth(h)
        assert reply1["type"] == "auth_ok"
        ws2, reply2 = await auth(h)
        assert reply2 == {"type": "auth_fail", "reason": "busy"}
        await ws1.close()

    asyncio.run(go())


def test_never_ack_gets_exactly_two_frames(host):
    h = host()

    async def go():
        ws, _ = await auth(h)
        assert await count_frames(ws, 1.5, ack=False) == 2
        await ws.close()

    asyncio.run(go())


def test_ack_keeps_frames_flowing(host):
    h = host()

    async def go():
        ws, _ = await auth(h)
        assert await count_frames(ws, 1.5, ack=True) >= 10
        await ws.close()

    asyncio.run(go())


def test_input_reaches_dispatcher(host):
    rec = Recorder()
    h = host(dispatcher_factory=lambda monitor: rec)

    async def go():
        ws, reply = await auth(h)
        assert reply["control"] is True
        await ws.send(encode({"type": "mouse_move", "x": 0.5, "y": 0.5}))
        for _ in range(50):
            if rec.msgs:
                break
            await asyncio.sleep(0.02)
        await ws.close()

    asyncio.run(go())
    assert {"type": "mouse_move", "x": 0.5, "y": 0.5} in rec.msgs


def test_viewer_drop_releases_held_keys(host):
    backend = FakeBackend()
    h = host(dispatcher_factory=lambda monitor: InputDispatcher(backend, monitor))

    async def go():
        ws, _ = await auth(h)
        await ws.send(encode({"type": "key_down", "key": "shift"}))
        await asyncio.sleep(0.2)
        await ws.close()

    asyncio.run(go())
    for _ in range(50):
        if ("key", {"key": "shift"}, False) in backend.calls:
            break
        time.sleep(0.02)
    assert ("key", {"key": "shift"}, False) in backend.calls


def test_settings_change_quality(host):
    caps = []

    def factory():
        caps.append(FakeCapturer())
        return caps[-1]

    h = host(capturer_factory=factory)

    async def go():
        ws, _ = await auth(h)
        await ws.send(encode({"type": "settings", "quality": "high"}))
        await count_frames(ws, 0.5, ack=True)
        await ws.close()

    asyncio.run(go())
    assert caps[0].quality == "high"


def test_status_reports_viewer_connected(host):
    seen = []
    h = host(on_status=seen.append)

    async def go():
        ws, _ = await auth(h)
        await asyncio.sleep(0.1)
        await ws.close()

    asyncio.run(go())
    time.sleep(0.2)
    assert any("đang xem" in s for s in seen)


def test_plain_http_get_says_hello(host):
    h = host()
    with urllib.request.urlopen(f"http://127.0.0.1:{h.port}/", timeout=5) as resp:
        assert resp.status == 200
        assert b"UltraView" in resp.read()


def test_port_in_use_raises(host):
    h = host()
    other = HostServer("123456", port=h.port, bind="127.0.0.1",
                       capturer_factory=FakeCapturer, dispatcher_factory=None)
    with pytest.raises(OSError):
        other.start()
