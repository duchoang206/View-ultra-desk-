import threading
import time

import pytest

from ultraview.client import ViewerClient
from ultraview.host import HostServer

from fakes import FakeCapturer, Recorder, free_port


class Events:
    def __init__(self):
        self.frames = []
        self.status = []
        self.closed = []
        self.got_frame = threading.Event()
        self.got_closed = threading.Event()

    def on_frame(self, img):
        self.frames.append(img)
        self.got_frame.set()

    def on_status(self, text):
        self.status.append(text)

    def on_closed(self, reason):
        self.closed.append(reason)
        self.got_closed.set()


@pytest.fixture
def hosts():
    started = []

    def make(port=0, **kw):
        kw.setdefault("capturer_factory", FakeCapturer)
        kw.setdefault("dispatcher_factory", None)
        h = HostServer("123456", port=port, bind="127.0.0.1", **kw)
        h.start()
        started.append(h)
        return h

    yield make
    for h in started:
        h.stop()


@pytest.fixture
def clients():
    made = []

    def make(target, password, ev, **kw):
        c = ViewerClient(target, password, ev.on_frame, ev.on_status, ev.on_closed, **kw)
        c.start()
        made.append(c)
        return c

    yield make
    for c in made:
        c.close()


def test_receives_decoded_frame(hosts, clients):
    h = hosts()
    ev = Events()
    clients(f"127.0.0.1:{h.port}", "123456", ev)
    assert ev.got_frame.wait(5)
    assert ev.frames[0].size == (32, 20)


def test_wrong_password_closes_with_message(hosts, clients):
    h = hosts()
    ev = Events()
    clients(f"127.0.0.1:{h.port}", "000000", ev)
    assert ev.got_closed.wait(5)
    assert ev.closed == ["Sai mật khẩu"]


def test_busy_host_message(hosts, clients):
    h = hosts()
    first, second = Events(), Events()
    clients(f"127.0.0.1:{h.port}", "123456", first)
    assert first.got_frame.wait(5)
    clients(f"127.0.0.1:{h.port}", "123456", second)
    assert second.got_closed.wait(5)
    assert second.closed == ["Máy kia đang bị người khác xem"]


def test_retries_until_host_appears(hosts, clients):
    port = free_port()
    ev = Events()
    clients(f"127.0.0.1:{port}", "123456", ev, retries=10, retry_delay=0.3)
    time.sleep(0.8)
    hosts(port=port)
    assert ev.got_frame.wait(8)


def test_unreachable_gives_up(clients):
    port = free_port()
    ev = Events()
    clients(f"127.0.0.1:{port}", "123456", ev, retries=1, retry_delay=0.1)
    assert ev.got_closed.wait(10)
    assert ev.closed[0].startswith("Không kết nối được")


def test_invalid_target(clients):
    ev = Events()
    clients("   ", "123456", ev)
    assert ev.got_closed.wait(5)
    assert ev.closed == ["Link hoặc IP không hợp lệ"]


def test_send_input_reaches_host(hosts, clients):
    rec = Recorder()
    h = hosts(dispatcher_factory=lambda monitor: rec)
    ev = Events()
    c = clients(f"127.0.0.1:{h.port}", "123456", ev)
    assert ev.got_frame.wait(5)
    assert c.control is True
    c.send_input({"type": "mouse_move", "x": 0.25, "y": 0.75})
    for _ in range(100):
        if rec.msgs:
            break
        time.sleep(0.02)
    assert {"type": "mouse_move", "x": 0.25, "y": 0.75} in rec.msgs


def test_close_reports_none_once(hosts, clients):
    h = hosts()
    ev = Events()
    c = clients(f"127.0.0.1:{h.port}", "123456", ev)
    assert ev.got_frame.wait(5)
    c.close()
    c.close()
    assert ev.got_closed.wait(5)
    time.sleep(0.3)
    assert ev.closed == [None]


def test_host_stopping_reports_lost_connection(hosts, clients):
    h = hosts()
    ev = Events()
    clients(f"127.0.0.1:{h.port}", "123456", ev)
    assert ev.got_frame.wait(5)
    h.stop()
    assert ev.got_closed.wait(5)
    assert ev.closed == ["Mất kết nối với máy kia"]


def test_default_retry_window_outlasts_negative_dns_cache():
    # trycloudflare.com answers NXDOMAIN with a 30 s negative TTL; a viewer that
    # asked too early must keep trying past that window.
    c = ViewerClient("x.trycloudflare.com", "1", None, None, None)
    assert c.retries * c.retry_delay >= 45
