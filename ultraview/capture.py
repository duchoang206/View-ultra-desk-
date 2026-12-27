"""Primary-monitor screen capture -> JPEG frames."""

from __future__ import annotations

import io
import sys
import threading

from PIL import Image, ImageDraw

from .protocol import DEFAULT_QUALITY, QUALITY

# Mouse-pointer arrow drawn on frames (mss does not capture the cursor on Windows).
_ARROW = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11)]


def _windows_cursor_pos():
    import ctypes
    from ctypes import wintypes

    pt = wintypes.POINT()

    def pos():
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return pt.x, pt.y
        return None

    return pos


def _new_mss():
    import mss

    factory = getattr(mss, "MSS", None) or mss.mss  # mss >= 10.2 renamed the class
    if sys.platform.startswith("linux"):
        try:
            return factory(with_cursor=True)  # X server draws the real pointer
        except TypeError:
            pass
    return factory()


class ScreenCapturer:
    """Grabs the primary monitor, downsizes it and encodes JPEG.

    grab_raw / monitor / cursor_pos are test seams. By default an mss instance is
    created lazily in the thread that calls grab() (mss handles are thread-bound).
    """

    def __init__(self, quality: str = DEFAULT_QUALITY, grab_raw=None, monitor=None, cursor_pos=None):
        self.quality = quality if quality in QUALITY else DEFAULT_QUALITY
        self._local = threading.local()
        self._grab_raw = grab_raw or self._mss_grab
        if monitor is None:
            with _new_mss() as sct:
                screens = sct.monitors[1:]
                primary = next((m for m in screens if m.get("is_primary")), screens[0])
                monitor = {k: primary[k] for k in ("left", "top", "width", "height")}
        self.monitor = monitor
        if cursor_pos is None:
            cursor_pos = _windows_cursor_pos() if sys.platform.startswith("win") else (lambda: None)
        self._cursor_pos = cursor_pos
        self._last = None

    def _mss_grab(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = self._local.sct = _new_mss()
        shot = sct.grab(self.monitor)
        return shot.width, shot.height, shot.bgra, "BGRX"

    def set_quality(self, name: str) -> None:
        if name in QUALITY:
            self.quality = name
            self._last = None

    def grab(self) -> bytes | None:
        w, h, data, rawmode = self._grab_raw()
        cursor = self._cursor_pos()
        key = (data, cursor)
        if key == self._last:
            return None
        self._last = key

        img = Image.frombuffer("RGB", (w, h), data, "raw", rawmode, 0, 1)
        if cursor is not None:
            cx, cy = cursor[0] - self.monitor["left"], cursor[1] - self.monitor["top"]
            if 0 <= cx < w and 0 <= cy < h:
                img = img.copy() if img.readonly else img
                ImageDraw.Draw(img).polygon(
                    [(cx + dx, cy + dy) for dx, dy in _ARROW], fill="white", outline="black"
                )

        max_w, jpeg_q = QUALITY[self.quality]
        if w > max_w:
            img = img.resize((max_w, round(h * max_w / w)), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=jpeg_q)
        return buf.getvalue()
