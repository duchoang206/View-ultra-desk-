"""X11 backend logic, exercised with a fake X display (runs on any OS)."""

import pytest

pytest.importorskip("Xlib")

from Xlib import X  # noqa: E402

import ultraview.input_x11 as x11  # noqa: E402

SHIFT_KC, A_KC, ONE_KC, RETURN_KC = 50, 38, 10, 36


class FakeDisplay:
    # keycode -> (unshifted keysym, shifted keysym)
    KEYMAP = {SHIFT_KC: (0xFFE1, 0xFFE1), A_KC: (0x61, 0x41), ONE_KC: (0x31, 0x21), RETURN_KC: (0xFF0D, 0xFF0D)}

    def keysym_to_keycode(self, keysym):
        for kc, syms in self.KEYMAP.items():
            if keysym in syms:
                return kc
        return 0

    def keycode_to_keysym(self, kc, index):
        return self.KEYMAP[kc][index]

    def sync(self):
        pass


@pytest.fixture
def backend(monkeypatch):
    events = []
    monkeypatch.setattr(x11.xtest, "fake_input",
                        lambda d, ev, detail=0, **kw: events.append((ev, detail, kw) if kw else (ev, detail)))
    b = x11.X11Backend(FakeDisplay())
    b.events = events
    return b


def test_plain_letter(backend):
    backend.key({"char": "a"}, True)
    backend.key({"char": "a"}, False)
    assert backend.events == [(X.KeyPress, A_KC), (X.KeyRelease, A_KC)]


def test_uppercase_without_shift_adds_temporary_shift(backend):
    backend.key({"char": "A"}, True)
    assert backend.events == [(X.KeyPress, SHIFT_KC), (X.KeyPress, A_KC), (X.KeyRelease, SHIFT_KC)]


def test_shifted_symbol_with_shift_held_sends_plain_key(backend):
    backend.key({"key": "shift"}, True)
    backend.key({"char": "!"}, True)
    assert backend.events == [(X.KeyPress, SHIFT_KC), (X.KeyPress, ONE_KC)]


def test_special_key(backend):
    backend.key({"key": "enter"}, True)
    assert backend.events == [(X.KeyPress, RETURN_KC)]


def test_unmapped_char_is_ignored(backend):
    backend.key({"char": "ă"}, True)
    backend.key({"key": "f12"}, True)
    assert backend.events == []


def test_mouse_move_buttons_and_scroll(backend):
    backend.move(10, 20)
    backend.button("right", True)
    backend.scroll(-2)
    assert backend.events == [
        (X.MotionNotify, 0, {"x": 10, "y": 20}),
        (X.ButtonPress, 3),
        (X.ButtonPress, 5), (X.ButtonRelease, 5),
        (X.ButtonPress, 5), (X.ButtonRelease, 5),
    ]
