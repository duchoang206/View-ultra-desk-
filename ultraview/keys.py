"""Viewer-side keyboard helpers: map Tk key events to protocol key specs.

A key spec is either {"key": <special name>} or {"char": <one character>}.
Special names are understood by both host backends (see input_win / input_x11).
"""

from __future__ import annotations

_SPECIAL = {
    "Return": "enter", "KP_Enter": "enter",
    "BackSpace": "backspace",
    "Tab": "tab", "ISO_Left_Tab": "tab",
    "Escape": "esc",
    "Delete": "delete", "KP_Delete": "delete",
    "Insert": "insert", "KP_Insert": "insert",
    "Home": "home", "KP_Home": "home",
    "End": "end", "KP_End": "end",
    "Prior": "page_up", "KP_Prior": "page_up",
    "Next": "page_down", "KP_Next": "page_down",
    "Up": "up", "KP_Up": "up",
    "Down": "down", "KP_Down": "down",
    "Left": "left", "KP_Left": "left",
    "Right": "right", "KP_Right": "right",
    "Shift_L": "shift", "Shift_R": "shift",
    "Control_L": "ctrl", "Control_R": "ctrl",
    "Alt_L": "alt", "Alt_R": "alt", "Meta_L": "alt", "Meta_R": "alt",
    "Super_L": "super", "Super_R": "super", "Win_L": "super", "Win_R": "super",
    "Caps_Lock": "caps_lock",
    "space": "space",
    "Menu": "menu", "App": "menu",
}
_SPECIAL.update({f"F{i}": f"f{i}" for i in range(1, 13)})


def tk_to_key(keysym: str, char: str) -> dict | None:
    """Translate a Tk (keysym, char) pair into a key spec, or None if unmappable."""
    name = _SPECIAL.get(keysym)
    if name:
        return {"key": name}
    if char and len(char) == 1 and char.isprintable():
        return {"char": char}
    if keysym and len(keysym) == 1:
        # e.g. Ctrl+C: Tk gives char "\x03" but keysym "c"
        return {"char": keysym}
    return None


class KeyTracker:
    """Remembers what was sent for each physical key so releases always match presses."""

    def __init__(self) -> None:
        self._held: dict[int, dict] = {}

    def press(self, keycode: int, key: dict) -> dict:
        self._held[keycode] = key
        return key

    def release(self, keycode: int) -> dict | None:
        return self._held.pop(keycode, None)

    def release_all(self) -> list[dict]:
        keys = list(self._held.values())
        self._held.clear()
        return keys
