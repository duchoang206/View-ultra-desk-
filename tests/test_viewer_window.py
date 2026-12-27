import time
import tkinter as tk

import pytest

import ultraview.viewer_window as vw


class FakeClient:
    def __init__(self, target, password, on_frame, on_status, on_closed, on_connected):
        self.on_closed = on_closed
        self.control = True

    def start(self):
        pass

    def close(self):
        self.on_closed(None)

    def send_input(self, msg):
        pass

    def set_quality(self, name):
        pass


def pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def test_disconnect_leaves_no_dangling_tk_callbacks(monkeypatch, capfd):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no display: {exc}")
    root.withdraw()
    monkeypatch.setattr(vw, "ViewerClient", FakeClient)
    finished = []
    try:
        win = vw.ViewerWindow(root, "127.0.0.1", "123456", False, finished.append)
        pump(root, 0.2)
        win.disconnect()
        pump(root, 3.5)  # past the 3 s fallback timer
    finally:
        root.destroy()
    assert finished == [None]
    err = capfd.readouterr().err
    assert "invalid command name" not in err
