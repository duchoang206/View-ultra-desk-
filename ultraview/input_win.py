"""Windows input injection via SendInput (ctypes, no extra dependencies)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

MAPVK_VK_TO_VSC = 0

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT

VK = {
    "enter": 0x0D, "backspace": 0x08, "tab": 0x09, "esc": 0x1B,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "page_up": 0x21, "page_down": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "shift": 0xA0, "ctrl": 0xA2, "alt": 0xA4, "super": 0x5B,
    "caps_lock": 0x14, "space": 0x20, "menu": 0x5D,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})

EXTENDED = {"delete", "insert", "home", "end", "page_up", "page_down",
            "up", "down", "left", "right", "super", "menu"}

_BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def _send(inp: INPUT) -> None:
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
        raise OSError(ctypes.get_last_error(), "SendInput failed")


def _mouse(flags: int, data: int = 0) -> None:
    inp = INPUT(type=INPUT_MOUSE)
    inp.u.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
    _send(inp)


def _key_vk(vk: int, down: bool, extended: bool = False) -> None:
    flags = (0 if down else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if extended else 0)
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    _send(inp)


def _key_unicode(char: str, down: bool) -> None:
    flags = KEYEVENTF_UNICODE | (0 if down else KEYEVENTF_KEYUP)
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(0, ord(char), flags, 0, 0)
    _send(inp)


class WindowsBackend:
    def __init__(self) -> None:
        self._shift_down = False

    def move(self, x: int, y: int) -> None:
        user32.SetCursorPos(x, y)

    def button(self, name: str, down: bool) -> None:
        down_flag, up_flag = _BUTTON_FLAGS[name]
        _mouse(down_flag if down else up_flag)

    def scroll(self, dy: int) -> None:
        _mouse(MOUSEEVENTF_WHEEL, dy * WHEEL_DELTA)

    def key(self, spec: dict, down: bool) -> None:
        name = spec.get("key")
        if name:
            vk = VK.get(name)
            if vk is None:
                return
            if name == "shift":
                self._shift_down = down
            _key_vk(vk, down, name in EXTENDED)
            return

        char = spec["char"]
        if ord(char) > 0xFFFF:
            return  # outside the BMP: not representable in one UTF-16 unit
        res = user32.VkKeyScanW(char)
        if res != -1:
            vk, mods = res & 0xFF, (res >> 8) & 0xFF
            # Use the real key when its modifier needs match what is held, so
            # shortcuts such as Ctrl+C or Ctrl+Shift+A keep working.
            if (mods == 0 and not self._shift_down) or (mods == 1 and self._shift_down):
                _key_vk(vk, down)
                return
        _key_unicode(char, down)
