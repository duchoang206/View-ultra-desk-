from ultraview.keys import KeyTracker, tk_to_key


def test_tk_special():
    assert tk_to_key("Return", "\r") == {"key": "enter"}


def test_tk_keypad_enter_is_enter():
    assert tk_to_key("KP_Enter", "\r") == {"key": "enter"}


def test_tk_plain_letter():
    assert tk_to_key("a", "a") == {"char": "a"}


def test_tk_shifted_symbol():
    assert tk_to_key("exclam", "!") == {"char": "!"}


def test_tk_ctrl_letter_uses_keysym():
    assert tk_to_key("c", "\x03") == {"char": "c"}


def test_tk_modifier():
    assert tk_to_key("Shift_L", "") == {"key": "shift"}
    assert tk_to_key("Control_R", "") == {"key": "ctrl"}


def test_tk_function_key():
    assert tk_to_key("F5", "") == {"key": "f5"}


def test_tk_space():
    assert tk_to_key("space", " ") == {"key": "space"}


def test_tk_unknown():
    assert tk_to_key("XF86AudioMute", "") is None


def test_tracker_release_matches_press():
    t = KeyTracker()
    t.press(49, {"char": "!"})
    assert t.release(49) == {"char": "!"}
    assert t.release(49) is None


def test_tracker_release_all():
    t = KeyTracker()
    t.press(1, {"key": "shift"})
    t.press(2, {"char": "a"})
    released = t.release_all()
    assert sorted(map(str, released)) == sorted(map(str, [{"key": "shift"}, {"char": "a"}]))
    assert t.release_all() == []
