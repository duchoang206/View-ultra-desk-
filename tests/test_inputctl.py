from ultraview.inputctl import InputDispatcher, to_screen_xy


class FakeBackend:
    def __init__(self):
        self.calls = []

    def move(self, x, y):
        self.calls.append(("move", x, y))

    def button(self, name, down):
        self.calls.append(("button", name, down))

    def scroll(self, dy):
        self.calls.append(("scroll", dy))

    def key(self, spec, down):
        self.calls.append(("key", spec, down))


MON = {"left": 0, "top": 0, "width": 100, "height": 100}


def test_to_screen_xy():
    mon = {"left": -1920, "top": 0, "width": 1920, "height": 1080}
    assert to_screen_xy(0.5, 0.5, mon) == (-960, 540)


def test_to_screen_xy_clamps():
    mon = {"left": 0, "top": 0, "width": 100, "height": 50}
    assert to_screen_xy(2, -1, mon) == (99, 0)


def test_dispatcher_routes_and_ignores_garbage():
    fake = FakeBackend()
    d = InputDispatcher(fake, MON)
    d.handle({"type": "mouse_down", "button": "left", "x": 0.1, "y": 0.2})
    d.handle({"type": "key_down", "char": "a"})
    d.handle({"type": "mouse_move", "x": "bad"})
    d.handle({"type": "nope"})
    assert fake.calls == [("move", 10, 20), ("button", "left", True), ("key", {"char": "a"}, True)]


def test_dispatcher_mouse_up_scroll_key_up():
    fake = FakeBackend()
    d = InputDispatcher(fake, MON)
    d.handle({"type": "mouse_up", "button": "right", "x": 0.5, "y": 0.5})
    d.handle({"type": "scroll", "dy": -2})
    d.handle({"type": "key_up", "key": "enter"})
    assert fake.calls == [
        ("move", 50, 50),
        ("button", "right", False),
        ("scroll", -2),
        ("key", {"key": "enter"}, False),
    ]


def test_dispatcher_rejects_unknown_button_and_empty_key():
    fake = FakeBackend()
    d = InputDispatcher(fake, MON)
    d.handle({"type": "mouse_down", "button": "laser", "x": 0.1, "y": 0.1})
    d.handle({"type": "key_down"})
    d.handle({"type": "key_down", "char": "ab"})
    assert ("button", "laser", True) not in fake.calls
    assert not any(c[0] == "key" for c in fake.calls)


def test_release_all_releases_held_keys_and_buttons():
    fake = FakeBackend()
    d = InputDispatcher(fake, MON)
    d.handle({"type": "key_down", "key": "shift"})
    d.handle({"type": "mouse_down", "button": "left", "x": 0, "y": 0})
    d.handle({"type": "key_down", "char": "a"})
    d.handle({"type": "key_up", "char": "a"})
    fake.calls.clear()
    d.release_all()
    assert sorted(fake.calls, key=str) == sorted(
        [("key", {"key": "shift"}, False), ("button", "left", False)], key=str
    )
    fake.calls.clear()
    d.release_all()
    assert fake.calls == []


def test_dispatcher_survives_backend_errors():
    class Boom(FakeBackend):
        def key(self, spec, down):
            raise OSError("injection failed")

    d = InputDispatcher(Boom(), MON)
    d.handle({"type": "key_down", "char": "a"})  # must not raise
