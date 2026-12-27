import io

import pytest
from PIL import Image

from ultraview.capture import ScreenCapturer


def fake_source(w, h, color=(10, 20, 30)):
    data = bytes(color) * (w * h)
    return lambda: (w, h, data, "RGB")


def mon(w, h):
    return {"left": 0, "top": 0, "width": w, "height": h}


def size_of(jpeg: bytes):
    return Image.open(io.BytesIO(jpeg)).size


def test_grab_returns_jpeg():
    cap = ScreenCapturer(grab_raw=fake_source(64, 48), monitor=mon(64, 48), cursor_pos=lambda: None)
    frame = cap.grab()
    assert frame[:2] == b"\xff\xd8"


def test_medium_downscales_to_1280_wide():
    cap = ScreenCapturer("medium", grab_raw=fake_source(2560, 1440), monitor=mon(2560, 1440), cursor_pos=lambda: None)
    assert size_of(cap.grab()) == (1280, 720)


def test_never_upscales():
    cap = ScreenCapturer("high", grab_raw=fake_source(800, 600), monitor=mon(800, 600), cursor_pos=lambda: None)
    assert size_of(cap.grab()) == (800, 600)


def test_unchanged_frame_returns_none():
    cap = ScreenCapturer(grab_raw=fake_source(64, 48), monitor=mon(64, 48), cursor_pos=lambda: None)
    assert cap.grab() is not None
    assert cap.grab() is None


def test_set_quality_resends_and_resizes():
    cap = ScreenCapturer("medium", grab_raw=fake_source(2560, 1440), monitor=mon(2560, 1440), cursor_pos=lambda: None)
    cap.grab()
    cap.set_quality("high")
    frame = cap.grab()
    assert frame is not None and size_of(frame) == (1920, 1080)


def test_set_quality_ignores_unknown():
    cap = ScreenCapturer("low", grab_raw=fake_source(2560, 1440), monitor=mon(2560, 1440), cursor_pos=lambda: None)
    cap.set_quality("ultra")
    assert size_of(cap.grab()) == (960, 540)


def test_cursor_move_resends_and_is_drawn():
    pos = [(10, 10)]
    cap = ScreenCapturer(grab_raw=fake_source(64, 48, (0, 0, 0)), monitor=mon(64, 48), cursor_pos=lambda: pos[0])
    first = cap.grab()
    pos[0] = (40, 30)
    second = cap.grab()
    assert second is not None
    img = Image.open(io.BytesIO(second)).convert("L")
    assert img.getpixel((42, 36)) > 100  # arrow body is white on a black screen
    assert first != second


def test_real_screen_grab():
    try:
        cap = ScreenCapturer()
    except Exception as exc:  # no display available
        pytest.skip(f"no screen: {exc}")
    frame = cap.grab()
    assert frame[:2] == b"\xff\xd8"
    assert cap.monitor["width"] > 0 and cap.monitor["height"] > 0
