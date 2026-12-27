# UltraView Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A cross-platform (Windows + Ubuntu/X11) remote desktop app: share your screen through a free Cloudflare quick tunnel (or direct IP), view and control the other machine.

**Architecture:** One Python package `ultraview` with a tkinter GUI. The host side runs a WebSocket server (asyncio, background thread) that streams JPEG frames of the primary monitor and injects received mouse/keyboard events; `cloudflared` exposes it as `https://xxx.trycloudflare.com`. The viewer side is a WebSocket client (asyncio, background thread) that hands decoded frames to a Tk window and sends input events back.

**Tech Stack:** Python ≥3.10, `websockets>=13` (new `websockets.asyncio` API), `mss`, `Pillow`, `python-xlib` (Linux only), ctypes `SendInput` (Windows), tkinter, pytest, `cloudflared` binary.

**Spec:** `docs/superpowers/specs/2026-12-27-ultra-view-design.md`

## Global Constraints

- Must run on Python 3.10 (Ubuntu 22.04): no `asyncio.TaskGroup`, no `except*`, no 3.11+ stdlib APIs.
- No `pynput` (on Linux it pulls `evdev`, which only ships as source and needs a C compiler). Input injection is our own: ctypes on Windows, python-xlib XTest on Linux.
- `requirements.txt`: `websockets>=13`, `mss>=9`, `Pillow>=10`, `python-xlib>=0.33; sys_platform == "linux"`.
- Default port `8765`. Password: 6 random digits (`secrets`), new each time sharing starts.
- 5 consecutive wrong passwords → reject all auth for 60 seconds.
- At most 1 viewer at a time; a second one gets `auth_fail` with reason `busy`.
- At most 2 unacknowledged frames in flight. Target 20 fps. Identical consecutive frames are not sent.
- Quality presets: `low` = max width 960, JPEG 45; `medium` (default) = 1280, 60; `high` = 1920, 75.
- All user-facing text in Vietnamese; code and comments in English.
- `*.sh` checked in with LF, `*.bat` with CRLF (`.gitattributes`).

## Review Focus

- Windows display scaling (125%/150%): clicks must land where the viewer clicked → process is DPI-aware before any capture; normalized→pixel mapping uses the captured monitor's geometry (test in Task 2).
- Viewer window loses focus, or Shift is released before the letter: no key may stay stuck on the host → key tracker releases by keycode and releases everything on focus loss (test in Task 2).
- Slow tunnel: latency must not pile up → a viewer that never acks receives exactly 2 frames (test in Task 4).
- Link pasted in odd shapes (spaces, trailing slash, no scheme, `IP`, `IP:port`) must still connect (test in Task 1).
- Viewer connects seconds after the link appears (DNS not ready yet) → client retries instead of failing at once (test in Task 6).

---

### Task 1: Project scaffold + protocol helpers

**Files:**
- Create: `requirements.txt`, `requirements-dev.txt` (`pytest`), `run.bat`, `run.sh`, `.gitattributes`, `ultraview/__init__.py`, `ultraview/protocol.py`
- Test: `tests/test_protocol.py`

**Interfaces:**
- Produces (`ultraview/protocol.py`):
  - `DEFAULT_PORT = 8765`, `MAX_IN_FLIGHT = 2`, `TARGET_FPS = 20`
  - `QUALITY = {"low": (960, 45), "medium": (1280, 60), "high": (1920, 75)}`
  - `new_password() -> str` (6 digits)
  - `normalize_target(text: str) -> str` → a `ws://` or `wss://` URL; raises `ValueError` on empty input
  - `encode(msg: dict) -> str` / `decode(text: str) -> dict` (JSON; `decode` raises `ValueError` on non-object)

- [ ] **Step 1: Install Python on Windows** — `winget install -e --id Python.Python.3.12 --scope user`, create `.venv`, install requirements + dev requirements.
- [ ] **Step 2: Write failing tests** in `tests/test_protocol.py`:

```python
@pytest.mark.parametrize("raw,expected", [
    ("https://abc-def.trycloudflare.com", "wss://abc-def.trycloudflare.com/"),
    ("  https://abc-def.trycloudflare.com/  ", "wss://abc-def.trycloudflare.com/"),
    ("abc-def.trycloudflare.com", "wss://abc-def.trycloudflare.com/"),
    ("http://192.168.1.5:9000", "ws://192.168.1.5:9000/"),
    ("192.168.1.5", "ws://192.168.1.5:8765/"),
    ("100.64.0.7:8765", "ws://100.64.0.7:8765/"),
    ("wss://x.trycloudflare.com/", "wss://x.trycloudflare.com/"),
])
def test_normalize_target(raw, expected): assert normalize_target(raw) == expected
def test_normalize_target_empty_raises(): pytest.raises(ValueError, normalize_target, "   ")
def test_new_password_is_6_digits(): p = new_password(); assert len(p) == 6 and p.isdigit()
def test_decode_rejects_non_object(): pytest.raises(ValueError, decode, "[1]")
```

Rule for bare hostnames: contains a letter and a dot and no port → `wss://host/`; otherwise `ws://host:8765/`.

- [ ] **Step 3: Run** `.venv\Scripts\python -m pytest tests/test_protocol.py -v` → FAIL (module missing).
- [ ] **Step 4: Implement** `ultraview/protocol.py`.
- [ ] **Step 5: Run** the same command → PASS.
- [ ] **Step 6: Write `run.bat` / `run.sh`** — create `.venv` if missing; `pip install -r requirements.txt` only when `requirements.txt` differs from the copy saved in `.venv/req.txt`; `run.sh` first checks `python3 -c "import tkinter, ensurepip"` and if that fails runs `sudo apt install -y python3-venv python3-tk`; both launch `python -m ultraview`. `.gitattributes`: `*.sh text eol=lf`, `*.bat text eol=crlf`.
- [ ] **Step 7: Commit.**

### Task 2: Input injection + key/mouse mapping

**Files:**
- Create: `ultraview/keys.py`, `ultraview/inputctl.py`, `ultraview/input_win.py`, `ultraview/input_x11.py`
- Test: `tests/test_keys.py`, `tests/test_inputctl.py`

**Interfaces:**
- Produces (`ultraview/keys.py`, viewer side, pure):
  - `tk_to_key(keysym: str, char: str) -> dict | None` → `{"key": name}` for special keys or `{"char": c}` for printable; `None` if unmappable. Special names: `enter backspace tab esc delete insert home end page_up page_down up down left right shift ctrl alt super caps_lock space f1..f12 menu`. Order: special keysym table first, then `char` if it is one printable character, else `keysym` if it is one character.
  - `class KeyTracker`: `press(keycode: int, key: dict) -> dict` (records and returns `key`; auto-repeat simply re-sends it), `release(keycode: int) -> dict | None` (returns the dict recorded at press, `None` if not held), `release_all() -> list[dict]`.
- Produces (`ultraview/inputctl.py`, host side):
  - `to_screen_xy(nx: float, ny: float, monitor: dict) -> tuple[int, int]` — clamps to [0,1]; `monitor` is an mss monitor dict (`left, top, width, height`).
  - `class InputDispatcher(backend, monitor: dict)` with `handle(msg: dict) -> None` for `mouse_move {x,y}`, `mouse_down/mouse_up {button: left|right|middle, x, y}`, `scroll {dy}` (+1 = up), `key_down/key_up {key|char}`; unknown types ignored; bad fields ignored (never raises).
  - `make_backend()` → Windows or X11 backend with methods `move(x, y)`, `button(name, down: bool)`, `scroll(dy: int)`, `key(spec: dict, down: bool)`.
  - `enable_dpi_awareness() -> None` (Windows: `SetProcessDpiAwareness(2)`, fallback `SetProcessDPIAware`; no-op elsewhere).
- Windows backend: `SetCursorPos`; `SendInput` mouse flags; wheel `WHEEL_DELTA=120`; keys: special names → VK table; `char` → `VkKeyScanW`, use the VK if no modifier bits needed, else `KEYEVENTF_UNICODE` with the char's scan.
- X11 backend: `Xlib.display.Display()`, `xtest.fake_input` for motion/buttons (scroll = button 4/5), keys via `string_to_keysym` (special names → X keysym table, chars via `XK` lookup by char/name) → `keysym_to_keycode`; unknown → ignore; `display.sync()` after each event.

- [ ] **Step 1: Write failing tests:**

```python
def test_tk_special(): assert tk_to_key("Return", "\r") == {"key": "enter"}
def test_tk_shifted_symbol(): assert tk_to_key("exclam", "!") == {"char": "!"}
def test_tk_ctrl_letter_uses_keysym(): assert tk_to_key("c", "\x03") == {"char": "c"}
def test_tk_modifier(): assert tk_to_key("Shift_L", "") == {"key": "shift"}
def test_tk_unknown(): assert tk_to_key("XF86AudioMute", "") is None
def test_tracker_release_matches_press():
    t = KeyTracker(); t.press(49, {"char": "!"}); assert t.release(49) == {"char": "!"}; assert t.release(49) is None
def test_tracker_release_all():
    t = KeyTracker(); t.press(1, {"key": "shift"}); t.press(2, {"char": "a"})
    assert sorted(map(str, t.release_all())) == sorted(map(str, [{"key": "shift"}, {"char": "a"}])); assert t.release_all() == []
def test_to_screen_xy(): assert to_screen_xy(0.5, 0.5, {"left": -1920, "top": 0, "width": 1920, "height": 1080}) == (-960, 540)
def test_to_screen_xy_clamps(): assert to_screen_xy(2, -1, {"left": 0, "top": 0, "width": 100, "height": 50}) == (99, 0)
def test_dispatcher_routes_and_ignores_garbage():  # FakeBackend records calls
    d = InputDispatcher(fake, {"left": 0, "top": 0, "width": 100, "height": 100})
    d.handle({"type": "mouse_down", "button": "left", "x": 0.1, "y": 0.2}); d.handle({"type": "key_down", "char": "a"})
    d.handle({"type": "mouse_move", "x": "bad"}); d.handle({"type": "nope"})
    assert fake.calls == [("move", 10, 20), ("button", "left", True), ("key", {"char": "a"}, True)]
```

- [ ] **Step 2: Run** `pytest tests/test_keys.py tests/test_inputctl.py -v` → FAIL.
- [ ] **Step 3: Implement** the four modules.
- [ ] **Step 4: Run** → PASS. Also smoke-check on Windows: `python -c "from ultraview.inputctl import make_backend; b=make_backend(); b.move(200,200)"` moves the cursor to (200,200).
- [ ] **Step 5: Commit.**

### Task 3: Screen capture

**Files:**
- Create: `ultraview/capture.py`
- Test: `tests/test_capture.py`

**Interfaces:**
- Produces: `class ScreenCapturer(quality: str = "medium", grab_raw=None)`:
  - `monitor: dict` (mss primary monitor `monitors[1]`)
  - `set_quality(name: str) -> None` (unknown names ignored); resets the change detector so the next frame is always sent
  - `grab() -> bytes | None` → JPEG bytes, or `None` if the raw pixels equal the previous grab
  - `grab_raw` (test seam): callable returning `(width, height, rgb_bytes)`; default uses an mss instance created lazily **in the calling thread** (mss handles are thread-bound).
  - Resize keeps aspect ratio so width ≤ preset max (never upscales).

- [ ] **Step 1: Write failing tests:** JPEG starts with `b"\xff\xd8"`; a 2560×1440 fake source at `medium` decodes to width 1280, height 720; same raw bytes twice → second `grab()` is `None`; after `set_quality("high")` the same bytes are sent again; real mss grab on this machine returns JPEG bytes (skip if no display).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS. **Step 5: Commit.**

### Task 4: Host server

**Files:**
- Create: `ultraview/host.py`
- Test: `tests/test_host.py`

**Interfaces:**
- Consumes: `protocol.*`, `ScreenCapturer` (Task 3), `InputDispatcher` (Task 2).
- Produces: `class HostServer(password: str, port: int = DEFAULT_PORT, capturer_factory=ScreenCapturer, dispatcher_factory=None, on_status=lambda text: None, lock_seconds: float = 60)`:
  - `start() -> None` (runs an asyncio loop in a daemon thread; returns once listening on `0.0.0.0:port`; raises `OSError` if the port is taken), `stop() -> None`
  - `port: int` (actual port; `port=0` picks a free one — tests use this)
  - Status strings passed to `on_status` (Vietnamese): viewer connected / disconnected / wrong password / locked.
- Behaviour: first message must be `auth` within 10 s; wrong → `{"type":"auth_fail","reason":"password"}`; locked → reason `locked`; busy → reason `busy`; ok → `{"type":"auth_ok","width":W,"height":H}` with the capturer's monitor size. Then a send loop (capture in a single-worker `ThreadPoolExecutor`, pace to `TARGET_FPS`, wait while `in_flight >= MAX_IN_FLIGHT`) and a receive loop (`ack` → `in_flight -= 1`; `settings` → `set_quality`; input types → dispatcher, unless dispatcher is `None`). Server uses `compression=None`, `max_size=2**20` for incoming. Non-WebSocket HTTP GET returns 200 "UltraView host" via `process_request`.

- [ ] **Step 1: Write failing tests** (fake capturer returns a fixed tiny JPEG with a counter byte so frames differ; fake dispatcher records messages; client via `websockets.asyncio.client.connect`):
  - `test_auth_ok_then_frame` — receives `auth_ok` with fake size, then a binary frame.
  - `test_wrong_password` — `auth_fail` reason `password`, socket closes.
  - `test_lockout_after_5_failures` — 5 wrong, then the right password → reason `locked`.
  - `test_second_viewer_busy`.
  - `test_never_ack_gets_exactly_two_frames` — after `auth_ok`, receive with 1.5 s timeout: exactly 2 frames.
  - `test_ack_keeps_frames_flowing` — acking each frame yields ≥ 10 frames in 1.5 s.
  - `test_input_reaches_dispatcher` — sending `{"type":"mouse_move","x":0.5,"y":0.5}` shows up in the fake dispatcher.
- [ ] **Step 2: Run** `pytest tests/test_host.py -v` → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS. **Step 5: Commit.**

### Task 5: Cloudflare tunnel

**Files:**
- Create: `ultraview/tunnel.py`
- Test: `tests/test_tunnel.py`

**Interfaces:**
- Produces:
  - `download_url(system: str, machine: str) -> str` — `https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-{windows|linux}-{amd64|arm64|386|arm}[.exe]`; raises `RuntimeError` for unsupported OS.
  - `find_tunnel_url(line: str) -> str | None` — regex `https://[a-z0-9-]+\.trycloudflare\.com`.
  - `class Tunnel(bin_dir: Path)`: `ensure_binary(on_progress) -> Path` (PATH first, then `bin_dir`, else download with `urllib` to a `.part` file, rename, `chmod +x` on Linux); `start(port: int, on_progress, timeout: float = 60) -> str` (spawn `cloudflared tunnel --no-autoupdate --url http://127.0.0.1:{port}`, `CREATE_NO_WINDOW` on Windows, read merged output in a thread, return the URL after both the URL line and a line containing `Registered tunnel connection` are seen, then sleep 3 s for DNS; raise `RuntimeError` with the last output lines on timeout or exit); `stop()` terminates the process.
- [ ] **Step 1: Write failing tests:** `download_url("Windows","AMD64")` ends with `cloudflared-windows-amd64.exe`; `download_url("Linux","x86_64")` ends with `cloudflared-linux-amd64`; `("Linux","aarch64")` → `-linux-arm64`; `find_tunnel_url("|  https://foo-bar-1.trycloudflare.com   |")` → that URL; unrelated line → `None`.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS. Integration is verified in Task 7. **Step 5: Commit.**

### Task 6: Viewer client

**Files:**
- Create: `ultraview/client.py`
- Test: `tests/test_client.py`

**Interfaces:**
- Consumes: `normalize_target`, `encode/decode`, `HostServer` (tests only).
- Produces: `class ViewerClient(target: str, password: str, on_frame, on_status, on_closed, retries: int = 5, retry_delay: float = 3.0)`:
  - `start()` (background thread + loop), `send_input(msg: dict)` (thread-safe; dropped if not connected), `set_quality(name)`, `close()`
  - `on_frame(img: PIL.Image.Image)` called from the background thread with a decoded image; the client sends `ack` right after calling it.
  - `on_status(text)` for progress; `on_closed(reason: str | None)` once — `None` = closed by user, else a Vietnamese error ("Sai mật khẩu", "Máy kia đang bị người khác xem", "Tạm khoá do nhập sai nhiều lần", "Không kết nối được: …").
  - Retries only connection errors (DNS, refused, timeout), not auth failures. `max_size=16 * 2**20`, `compression=None`, open timeout 15 s.
- [ ] **Step 1: Write failing tests** against a real `HostServer(port=0)` with fakes: right password → `on_frame` gets a `PIL.Image` of the fake size; wrong → `on_closed("Sai mật khẩu")`; `test_retries_until_host_appears` — client starts with `retry_delay=0.3` against a free port, host starts on that port 0.8 s later, client still gets a frame; `send_input` reaches the fake dispatcher.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS. **Step 5: Commit.**

### Task 7: GUI + end-to-end check

**Files:**
- Create: `ultraview/__main__.py`, `ultraview/app.py`, `ultraview/viewer_window.py`, `scripts/e2e_tunnel_check.py`

**Interfaces:**
- Consumes everything above.
- `__main__.py`: `enable_dpi_awareness()` first, then `App().run()`.
- `app.py` `class App` — main window per the spec layout (two columns, Vietnamese labels, Copy buttons via `clipboard_clear/append`); background work (download, tunnel, server) off the Tk thread, results marshalled back with `root.after`. Shows local IPv4 addresses (all non-loopback, via `socket.getaddrinfo(socket.gethostname())` plus a UDP-connect trick) with `:8765`. On Linux with `XDG_SESSION_TYPE == "wayland"` shows a red warning to log in with "Ubuntu on Xorg". Stops server and tunnel on close.
- `viewer_window.py` `class ViewerWindow(Toplevel)` — toolbar (Chỉ xem, Chất lượng, FPS, Ngắt kết nối); canvas letterboxing; frames come through a 1-slot "latest frame" holder polled every 15 ms with `after`; mouse coordinates normalized against the displayed image rect (ignore outside); mouse-move throttled to 60/s; Button 1/2/3 → left/middle/right, `<MouseWheel>` (Windows) and Button 4/5 (X11) → scroll; keys via `tk_to_key` + `KeyTracker`, handlers return `"break"`; `<FocusOut>` → release all; nothing is sent while "Chỉ xem" is on.
- `scripts/e2e_tunnel_check.py` — headless: start `HostServer` with the real capturer and `dispatcher_factory=None`, start `Tunnel`, connect a `ViewerClient` to the tunnel URL, print frame count and size after 10 s, exit non-zero if 0 frames.
- [ ] **Step 1:** Implement the GUI and the script.
- [ ] **Step 2:** Run the full test suite → all PASS.
- [ ] **Step 3:** Run `python scripts/e2e_tunnel_check.py` → prints a `trycloudflare.com` URL and ≥ 20 frames.
- [ ] **Step 4:** Launch `python -m ultraview`, start sharing, connect to own link with "Chỉ xem" on, screenshot both windows.
- [ ] **Step 5: Commit.**

### Task 8: README + GitHub

**Files:**
- Create: `README.md` (Vietnamese)

- [ ] **Step 1:** README: what it is; Windows setup (install Python, `git clone`, `run.bat`); Ubuntu setup (`sudo apt install git`, `git clone`, `chmod +x run.sh`, `./run.sh`, Xorg login with steps); how to share / connect; Tailscale fallback (install on both, use the `100.x.x.x` IP); limits (no audio/files, primary monitor only, Ctrl+Alt+Del and Alt+Tab stay local, direct-IP traffic not encrypted).
- [ ] **Step 2:** Commit; install `gh` (winget), user runs `gh auth login`; `gh repo create ultra-view --public --source . --push`.
- [ ] **Step 3:** Verify with `git ls-remote` and print the clone command for Ubuntu.
