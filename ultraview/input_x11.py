"""Linux (X11 / Xorg) input injection via the XTEST extension (python-xlib)."""

from __future__ import annotations

from Xlib import X, XK, display
from Xlib.ext import xtest

_KEYSYM_NAMES = {
    "enter": "Return", "backspace": "BackSpace", "tab": "Tab", "esc": "Escape",
    "delete": "Delete", "insert": "Insert", "home": "Home", "end": "End",
    "page_up": "Prior", "page_down": "Next",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "shift": "Shift_L", "ctrl": "Control_L", "alt": "Alt_L", "super": "Super_L",
    "caps_lock": "Caps_Lock", "space": "space", "menu": "Menu",
}
_KEYSYM_NAMES.update({f"f{i}": f"F{i}" for i in range(1, 13)})

_BUTTONS = {"left": 1, "middle": 2, "right": 3}


def char_to_keysym(char: str) -> int:
    code = ord(char)
    if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF:
        return code  # Latin-1 keysyms equal their code point
    return 0x01000000 | code


class X11Backend:
    def __init__(self, x_display=None) -> None:
        self._d = x_display or display.Display()
        self._shift_down = False
        self._shift_kc = self._d.keysym_to_keycode(XK.string_to_keysym("Shift_L"))

    def _fake(self, event_type: int, detail: int = 0, **kw) -> None:
        xtest.fake_input(self._d, event_type, detail, **kw)
        self._d.sync()

    def move(self, x: int, y: int) -> None:
        self._fake(X.MotionNotify, x=x, y=y)

    def button(self, name: str, down: bool) -> None:
        self._fake(X.ButtonPress if down else X.ButtonRelease, _BUTTONS[name])

    def scroll(self, dy: int) -> None:
        btn = 4 if dy > 0 else 5
        for _ in range(abs(dy)):
            self._fake(X.ButtonPress, btn)
            self._fake(X.ButtonRelease, btn)

    def key(self, spec: dict, down: bool) -> None:
        event = X.KeyPress if down else X.KeyRelease
        name = spec.get("key")
        if name:
            keysym_name = _KEYSYM_NAMES.get(name)
            if not keysym_name:
                return
            kc = self._d.keysym_to_keycode(XK.string_to_keysym(keysym_name))
            if not kc:
                return
            if name == "shift":
                self._shift_down = down
            self._fake(event, kc)
            return

        keysym = char_to_keysym(spec["char"])
        kc = self._d.keysym_to_keycode(keysym)
        if not kc:
            return  # character not on this keyboard layout
        needs_shift = self._d.keycode_to_keysym(kc, 0) != keysym
        if down and needs_shift and not self._shift_down:
            # e.g. the viewer has Caps Lock on: add Shift just for this key
            self._fake(X.KeyPress, self._shift_kc)
            self._fake(event, kc)
            self._fake(X.KeyRelease, self._shift_kc)
        else:
            self._fake(event, kc)
