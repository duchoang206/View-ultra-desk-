"""Host-side input handling: turn protocol messages into real mouse/keyboard events."""

from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)

BUTTONS = ("left", "right", "middle")
MAX_SCROLL_STEPS = 10


def to_screen_xy(nx: float, ny: float, monitor: dict) -> tuple[int, int]:
    """Map normalized (0..1) coordinates onto the captured monitor's pixels."""
    nx = min(max(float(nx), 0.0), 1.0)
    ny = min(max(float(ny), 0.0), 1.0)
    w, h = int(monitor["width"]), int(monitor["height"])
    x = int(monitor["left"]) + min(int(nx * w), w - 1)
    y = int(monitor["top"]) + min(int(ny * h), h - 1)
    return x, y


def _key_spec(msg: dict) -> dict | None:
    key = msg.get("key")
    if isinstance(key, str) and key:
        return {"key": key}
    char = msg.get("char")
    if isinstance(char, str) and len(char) == 1:
        return {"char": char}
    return None


class InputDispatcher:
    """Validates incoming input messages and forwards them to a platform backend.

    Never raises: bad messages and backend failures are logged and dropped.
    """

    def __init__(self, backend, monitor: dict) -> None:
        self.backend = backend
        self.monitor = monitor

    def handle(self, msg: dict) -> None:
        try:
            self._handle(msg)
        except Exception as exc:  # noqa: BLE001 - input must never kill the session
            log.debug("dropped input %r: %s", msg, exc)

    def _move(self, msg: dict) -> None:
        x, y = to_screen_xy(msg["x"], msg["y"], self.monitor)
        self.backend.move(x, y)

    def _handle(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "mouse_move":
            self._move(msg)
        elif kind in ("mouse_down", "mouse_up"):
            button = msg.get("button")
            if button not in BUTTONS:
                return
            if "x" in msg and "y" in msg:
                self._move(msg)
            self.backend.button(button, kind == "mouse_down")
        elif kind == "scroll":
            dy = max(-MAX_SCROLL_STEPS, min(MAX_SCROLL_STEPS, int(msg.get("dy", 0))))
            if dy:
                self.backend.scroll(dy)
        elif kind in ("key_down", "key_up"):
            spec = _key_spec(msg)
            if spec:
                self.backend.key(spec, kind == "key_down")


def make_backend():
    """Return the input backend for this OS."""
    if sys.platform.startswith("win"):
        from .input_win import WindowsBackend

        return WindowsBackend()
    if sys.platform.startswith("linux"):
        from .input_x11 import X11Backend

        return X11Backend()
    raise RuntimeError(f"Unsupported platform for remote control: {sys.platform}")


def enable_dpi_awareness() -> None:
    """On Windows, use physical pixels so capture and cursor coordinates agree."""
    if not sys.platform.startswith("win"):
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
