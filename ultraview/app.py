"""Main window: share this machine, or connect to another one."""

from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from . import __version__
from .capture import ScreenCapturer
from .host import HostServer, default_dispatcher
from .netinfo import local_ips
from .protocol import DEFAULT_PORT, format_invite, new_password, parse_invite
from .tunnel import Tunnel
from .viewer_window import ViewerWindow

log = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"
IS_WAYLAND = sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland"


class App:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title(f"UltraView {__version__} — xem & điều khiển máy tính từ xa")
        self.root.minsize(760, 400)
        style = ttk.Style(self.root)
        if "vista" not in style.theme_names() and "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Big.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Title.TLabel", font=("Segoe UI", 11, "bold"))

        self._ui: queue.Queue = queue.Queue()
        self.host: HostServer | None = None
        self.tunnel: Tunnel | None = None
        self.viewer: ViewerWindow | None = None
        self._share_gen = 0

        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1, uniform="col")
        outer.columnconfigure(1, weight=1, uniform="col")
        self._build_share(outer)
        self._build_connect(outer)

        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(50, self._drain_ui)

    # ---- layout -------------------------------------------------------------

    def _build_share(self, parent) -> None:
        box = ttk.LabelFrame(parent, text=" Cho phép điều khiển máy này ", padding=12)
        box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        box.columnconfigure(1, weight=1)

        self.var_tunnel = tk.BooleanVar(value=True)
        self.var_allow = tk.BooleanVar(value=True)
        self.chk_tunnel = ttk.Checkbutton(box, text="Dùng đường hầm Cloudflare (khác mạng)",
                                          variable=self.var_tunnel)
        self.chk_tunnel.grid(row=0, column=0, columnspan=3, sticky="w")
        self.chk_allow = ttk.Checkbutton(box, text="Cho phép điều khiển chuột / bàn phím",
                                         variable=self.var_allow)
        self.chk_allow.grid(row=1, column=0, columnspan=3, sticky="w")

        self.btn_share = ttk.Button(box, text="Bắt đầu chia sẻ", command=self.toggle_share)
        self.btn_share.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(10, 10))

        self.var_link = tk.StringVar()
        self.var_ips = tk.StringVar(value="—")
        self.var_pw = tk.StringVar(value="——————")
        ttk.Label(box, text="Link:").grid(row=3, column=0, sticky="w")
        ttk.Entry(box, textvariable=self.var_link, state="readonly").grid(row=3, column=1, sticky="ew", padx=4)
        ttk.Button(box, text="Copy", width=6, command=lambda: self._copy(self.var_link.get())).grid(row=3, column=2)
        ttk.Label(box, text="IP:").grid(row=4, column=0, sticky="w", pady=(6, 0))
        ttk.Label(box, textvariable=self.var_ips).grid(row=4, column=1, columnspan=2, sticky="w", padx=4, pady=(6, 0))
        ttk.Label(box, text="Mật khẩu:").grid(row=5, column=0, sticky="w", pady=(6, 0))
        ttk.Label(box, textvariable=self.var_pw, style="Big.TLabel").grid(row=5, column=1, sticky="w", padx=4, pady=(6, 0))
        ttk.Button(box, text="Copy", width=6, command=lambda: self._copy(self.var_pw.get())).grid(row=5, column=2, pady=(6, 0))
        self.btn_invite = ttk.Button(box, text="Copy link + mật khẩu để gửi", command=self._copy_invite,
                                     state="disabled")
        self.btn_invite.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 0))

        self.var_host_status = tk.StringVar(value="Chưa chia sẻ")
        ttk.Label(box, textvariable=self.var_host_status, wraplength=330, foreground="#1a5fb4").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(10, 0))
        if IS_WAYLAND:
            ttk.Label(
                box, wraplength=330, foreground="#c01c28",
                text="Ubuntu đang chạy Wayland: máy này chưa chia sẻ màn hình / cho điều khiển được. "
                     "Đăng xuất, bấm bánh răng ở góc màn hình đăng nhập, chọn \"Ubuntu on Xorg\" rồi đăng nhập lại.",
            ).grid(row=8, column=0, columnspan=3, sticky="w", pady=(10, 0))

    def _build_connect(self, parent) -> None:
        box = ttk.LabelFrame(parent, text=" Điều khiển máy khác ", padding=12)
        box.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        box.columnconfigure(0, weight=1)

        ttk.Label(box, text="Link hoặc IP của máy kia (dán cả tin nhắn cũng được):").grid(row=0, column=0, sticky="w")
        self.var_target = tk.StringVar()
        target = ttk.Entry(box, textvariable=self.var_target)
        target.grid(row=1, column=0, sticky="ew", pady=(2, 8))
        ttk.Label(box, text="Mật khẩu:").grid(row=2, column=0, sticky="w")
        self.var_rpw = tk.StringVar()
        rpw = ttk.Entry(box, textvariable=self.var_rpw, width=12)
        rpw.grid(row=3, column=0, sticky="w", pady=(2, 8))
        self.var_view_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Chỉ xem (không điều khiển)", variable=self.var_view_only).grid(
            row=4, column=0, sticky="w")
        self.btn_connect = ttk.Button(box, text="Kết nối", command=self.connect)
        self.btn_connect.grid(row=5, column=0, sticky="ew", pady=(10, 10))
        self.var_view_status = tk.StringVar()
        self.lbl_view_status = ttk.Label(box, textvariable=self.var_view_status, wraplength=330)
        self.lbl_view_status.grid(row=6, column=0, sticky="w")
        for entry in (target, rpw):
            entry.bind("<Return>", lambda e: self.connect())

    # ---- helpers --------------------------------------------------------------

    def post(self, fn, *args) -> None:
        """Run fn(*args) on the Tk thread (safe to call from any thread)."""
        self._ui.put((fn, args))

    def _drain_ui(self) -> None:
        while True:
            try:
                fn, args = self._ui.get_nowait()
            except queue.Empty:
                break
            try:
                fn(*args)
            except Exception:  # noqa: BLE001
                log.exception("UI update failed")
        self.root.after(50, self._drain_ui)

    def _copy(self, text: str) -> None:
        if text and not text.startswith("—"):
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update()

    def _copy_invite(self) -> None:
        link = self.var_link.get()
        if not link and not self.var_tunnel.get():
            link = self.var_ips.get().split(",")[0].strip()
        if not link or link.startswith(("—", "(")):
            self.var_host_status.set("Chưa có link — đợi thêm vài giây")
            return
        self._copy(format_invite(link, self.var_pw.get()))
        self.var_host_status.set("Đã copy — dán vào Zalo/Messenger gửi cho máy kia")

    # ---- sharing --------------------------------------------------------------

    def toggle_share(self) -> None:
        if self.host is None:
            self.start_share()
        else:
            self.stop_share()

    def start_share(self) -> None:
        self._share_gen += 1
        gen = self._share_gen
        password = new_password()
        dispatcher = default_dispatcher if self.var_allow.get() else None
        on_status = lambda text: self.post(self._host_status, gen, text)  # noqa: E731
        use_tunnel = self.var_tunnel.get()
        # Through Cloudflare only cloudflared (on this machine) connects, so stay off the LAN.
        bind = "127.0.0.1" if use_tunnel else "0.0.0.0"
        try:
            host = HostServer(password, port=DEFAULT_PORT, dispatcher_factory=dispatcher,
                              on_status=on_status, bind=bind)
            host.start()
        except OSError:
            host = HostServer(password, port=0, dispatcher_factory=dispatcher,
                              on_status=on_status, bind=bind)
            host.start()
        self.host = host
        self.var_pw.set(password)
        if use_tunnel:
            self.var_ips.set("(bỏ tick Cloudflare nếu muốn kết nối bằng IP)")
        else:
            self.var_ips.set(", ".join(f"{ip}:{host.port}" for ip in local_ips()) or "—")
        self.var_link.set("")
        self.btn_share.configure(text="Dừng chia sẻ")
        self.btn_invite.state(["!disabled"])
        for chk in (self.chk_tunnel, self.chk_allow):
            chk.state(["disabled"])
        self.var_host_status.set("Đang chuẩn bị...")
        threading.Thread(target=self._prepare_share, args=(gen, host.port, use_tunnel), daemon=True).start()

    def _prepare_share(self, gen: int, port: int, use_tunnel: bool) -> None:
        try:
            ScreenCapturer().grab()  # fail early if the screen cannot be captured
        except Exception as exc:  # noqa: BLE001
            self.post(self._host_status, gen, f"Không chụp được màn hình: {exc}")
            return
        if not use_tunnel:
            self.post(self._host_status, gen, "Sẵn sàng — máy kia nhập IP:port ở trên và mật khẩu")
            return
        tunnel = Tunnel(BIN_DIR)
        self.tunnel = tunnel
        try:
            url = tunnel.start(port, on_progress=lambda text: self.post(self._host_status, gen, text))
        except Exception as exc:  # noqa: BLE001
            log.exception("tunnel failed")
            self.post(self._host_status, gen,
                      f"{exc}\nBấm \"Dừng chia sẻ\" rồi thử lại, hoặc bỏ tick Cloudflare để "
                      f"kết nối bằng IP (cùng mạng hoặc qua Tailscale).")
            return
        if gen != self._share_gen:  # user pressed stop meanwhile
            tunnel.stop()
            return
        self.post(self._tunnel_ready, gen, url)

    def _tunnel_ready(self, gen: int, url: str) -> None:
        if gen != self._share_gen:
            return
        self.var_link.set(url)
        self.var_host_status.set("Sẵn sàng — bấm \"Copy link + mật khẩu để gửi\" rồi gửi cho máy kia")

    def _host_status(self, gen: int, text: str) -> None:
        if gen == self._share_gen and self.host is not None:
            self.var_host_status.set(text)

    def stop_share(self) -> None:
        self._share_gen += 1
        host, tunnel = self.host, self.tunnel
        self.host = self.tunnel = None
        threading.Thread(target=lambda: (tunnel and tunnel.stop(), host and host.stop()), daemon=True).start()
        self.var_link.set("")
        self.var_ips.set("—")
        self.var_pw.set("——————")
        self.btn_share.configure(text="Bắt đầu chia sẻ")
        self.btn_invite.state(["disabled"])
        for chk in (self.chk_tunnel, self.chk_allow):
            chk.state(["!disabled"])
        self.var_host_status.set("Chưa chia sẻ")

    # ---- viewing --------------------------------------------------------------

    def connect(self) -> None:
        if self.viewer is not None:
            self.viewer.lift()
            return
        target, pw_in_text = parse_invite(self.var_target.get())
        if pw_in_text and not self.var_rpw.get().strip():
            self.var_rpw.set(pw_in_text)
        if not target:
            self._view_status("Hãy nhập link hoặc IP của máy kia", error=True)
            return
        self.var_target.set(target)
        self._view_status("Đang kết nối...")
        self.btn_connect.state(["disabled"])
        self.viewer = ViewerWindow(self.root, target, self.var_rpw.get().strip(),
                                   self.var_view_only.get(), on_finished=self._viewer_finished)

    def _viewer_finished(self, reason) -> None:
        self.viewer = None
        self.btn_connect.state(["!disabled"])
        if reason:
            self._view_status(reason, error=True)
            messagebox.showerror("UltraView", reason, parent=self.root)
        else:
            self._view_status("Đã ngắt kết nối")

    def _view_status(self, text: str, error: bool = False) -> None:
        self.var_view_status.set(text)
        self.lbl_view_status.configure(foreground="#c01c28" if error else "")

    # ---- lifecycle ------------------------------------------------------------

    def quit(self) -> None:
        if self.viewer is not None:
            self.viewer.client.close()
        if self.tunnel is not None:
            self.tunnel.stop()
        if self.host is not None:
            self.host.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
