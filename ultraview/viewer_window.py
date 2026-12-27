"""Window that shows the remote screen and forwards mouse/keyboard input."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from .client import ViewerClient
from .keys import KeyTracker, tk_to_key

QUALITY_LABELS = {"Thấp": "low", "Vừa": "medium", "Cao": "high"}
POLL_MS = 15
_BUTTONS = {1: "left", 2: "middle", 3: "right"}


class ViewerWindow(tk.Toplevel):
    def __init__(self, master, target: str, password: str, view_only: bool, on_finished) -> None:
        super().__init__(master)
        self.title(f"UltraView — đang xem {target}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{int(sw * 0.8)}x{int(sh * 0.8)}+{int(sw * 0.1)}+{int(sh * 0.05)}")
        self.configure(bg="black")
        self._on_finished = on_finished
        self._events: queue.Queue = queue.Queue()
        self._latest = None
        self._latest_lock = threading.Lock()
        self._canvas_size = (int(sw * 0.8), int(sh * 0.8) - 40)
        self._img_rect = (0, 0, 0, 0)
        self._photo = None
        self._photo_size = None
        self._frames = 0
        self._fps_since = time.monotonic()
        self._pending_move = None
        self._saw_mousewheel = False
        self._keys = KeyTracker()
        self._finished = False

        # ---- toolbar
        bar = ttk.Frame(self, padding=(8, 4))
        bar.pack(side="top", fill="x")
        self.var_view_only = tk.BooleanVar(value=view_only)
        self.chk_view_only = ttk.Checkbutton(
            bar, text="Chỉ xem", variable=self.var_view_only, command=self._view_only_changed
        )
        self.chk_view_only.pack(side="left")
        ttk.Label(bar, text="   Chất lượng:").pack(side="left")
        self.var_quality = tk.StringVar(value="Vừa")
        quality = ttk.Combobox(bar, textvariable=self.var_quality, values=list(QUALITY_LABELS),
                               width=6, state="readonly")
        quality.pack(side="left", padx=4)
        quality.bind("<<ComboboxSelected>>", self._quality_changed)
        self.var_info = tk.StringVar(value="Đang kết nối...")
        ttk.Label(bar, textvariable=self.var_info).pack(side="left", padx=12)
        ttk.Button(bar, text="Ngắt kết nối", command=self.disconnect).pack(side="right")

        # ---- remote screen
        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0, takefocus=1)
        self.canvas.pack(side="top", fill="both", expand=True)
        self._image_item = self.canvas.create_image(0, 0, anchor="nw")
        self._text_item = self.canvas.create_text(
            10, 10, anchor="nw", fill="white", font=("Segoe UI", 14), text="Đang kết nối..."
        )
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress>", self._on_button_press)
        self.canvas.bind("<ButtonRelease>", self._on_button_release)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<KeyPress>", self._on_key_press)
        self.canvas.bind("<KeyRelease>", self._on_key_release)
        self.canvas.bind("<FocusOut>", lambda e: self._release_keys())
        self.protocol("WM_DELETE_WINDOW", self.disconnect)

        self.client = ViewerClient(
            target, password,
            on_frame=self._on_frame,
            on_status=lambda text: self._events.put(("status", text)),
            on_closed=lambda reason: self._events.put(("closed", reason)),
            on_connected=lambda info: self._events.put(("connected", info)),
        )
        self.client.start()
        self.canvas.focus_set()
        self.after(POLL_MS, self._poll)

    # ---- frames (client thread) -------------------------------------------

    def _on_frame(self, img: Image.Image) -> None:
        cw, ch = self._canvas_size
        if cw < 2 or ch < 2:
            return
        scale = min(cw / img.width, ch / img.height)
        w, h = max(1, int(img.width * scale)), max(1, int(img.height * scale))
        if (w, h) != img.size:
            img = img.resize((w, h), Image.Resampling.BILINEAR)
        rect = ((cw - w) // 2, (ch - h) // 2, w, h)
        with self._latest_lock:
            self._latest = (img, rect)

    # ---- Tk thread ----------------------------------------------------------

    def _poll(self) -> None:
        if self._finished:
            return
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.var_info.set(value)
                if not self._photo:
                    self.canvas.itemconfigure(self._text_item, text=value)
            elif kind == "connected":
                self._on_connected(value)
            elif kind == "closed":
                self._finish(value)
                return

        with self._latest_lock:
            latest, self._latest = self._latest, None
        if latest is not None:
            img, rect = latest
            if self._photo is not None and self._photo_size == img.size:
                self._photo.paste(img)
            else:
                self._photo = ImageTk.PhotoImage(img)
                self._photo_size = img.size
                self.canvas.itemconfigure(self._image_item, image=self._photo)
                self.canvas.itemconfigure(self._text_item, text="")
            self.canvas.coords(self._image_item, rect[0], rect[1])
            self._img_rect = rect
            self._frames += 1

        now = time.monotonic()
        if now - self._fps_since >= 1.0 and self._photo is not None:
            fps = self._frames / (now - self._fps_since)
            mode = "chỉ xem" if not self._can_control() else "đang điều khiển"
            self.var_info.set(f"{fps:.0f} khung hình/giây — {mode}")
            self._frames, self._fps_since = 0, now

        if self._pending_move is not None and self._can_control():
            nx, ny = self._pending_move
            self.client.send_input({"type": "mouse_move", "x": nx, "y": ny})
        self._pending_move = None
        self.after(POLL_MS, self._poll)

    def _on_connected(self, info: dict) -> None:
        if not info.get("control"):
            self.var_view_only.set(True)
            self.chk_view_only.state(["disabled"])
            self.var_info.set("Máy kia chỉ cho xem, không cho điều khiển")

    def _on_configure(self, event) -> None:
        self._canvas_size = (event.width, event.height)

    def _can_control(self) -> bool:
        return self.client.control and not self.var_view_only.get()

    def _norm(self, event):
        x0, y0, w, h = self._img_rect
        if w <= 0 or h <= 0:
            return None
        nx, ny = (event.x - x0) / w, (event.y - y0) / h
        if 0 <= nx <= 1 and 0 <= ny <= 1:
            return nx, ny
        return None

    def _send(self, msg: dict) -> None:
        if self._can_control():
            self.client.send_input(msg)

    def _on_motion(self, event) -> None:
        pos = self._norm(event)
        if pos is not None:
            self._pending_move = pos  # sent at most once per poll tick

    def _on_button_press(self, event):
        self.canvas.focus_set()
        if event.num in (4, 5):  # X11 wheel
            if not self._saw_mousewheel:
                self._send({"type": "scroll", "dy": 1 if event.num == 4 else -1})
            return "break"
        button = _BUTTONS.get(event.num)
        pos = self._norm(event)
        if button and pos:
            self._pending_move = None
            self._send({"type": "mouse_down", "button": button, "x": pos[0], "y": pos[1]})
        return "break"

    def _on_button_release(self, event):
        button = _BUTTONS.get(event.num)
        if button:
            msg = {"type": "mouse_up", "button": button}
            pos = self._norm(event)
            if pos:
                msg.update(x=pos[0], y=pos[1])
            self._send(msg)
        return "break"

    def _on_mousewheel(self, event):
        self._saw_mousewheel = True
        steps = int(event.delta / 120) or (1 if event.delta > 0 else -1)
        self._send({"type": "scroll", "dy": steps})
        return "break"

    def _on_key_press(self, event):
        spec = tk_to_key(event.keysym, event.char)
        if spec and self._can_control():
            self._keys.press(event.keycode, spec)
            self.client.send_input({"type": "key_down", **spec})
        return "break"

    def _on_key_release(self, event):
        spec = self._keys.release(event.keycode)
        if spec:
            self.client.send_input({"type": "key_up", **spec})
        return "break"

    def _release_keys(self) -> None:
        for spec in self._keys.release_all():
            self.client.send_input({"type": "key_up", **spec})

    def _view_only_changed(self) -> None:
        if self.var_view_only.get():
            self._release_keys()
        self.canvas.focus_set()

    def _quality_changed(self, _event=None) -> None:
        self.client.set_quality(QUALITY_LABELS.get(self.var_quality.get(), "medium"))
        self.canvas.focus_set()

    def disconnect(self) -> None:
        self._release_keys()
        self.client.close()
        # the client reports "closed" through the queue; force-finish if it never does
        self.after(3000, lambda: self._finish(None))

    def _finish(self, reason) -> None:
        if self._finished:
            return
        self._finished = True
        self.client.close()
        try:
            self.destroy()
        finally:
            self._on_finished(reason)
