"""Free Cloudflare quick tunnel (https://xxx.trycloudflare.com), no account needed."""

from __future__ import annotations

import collections
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

RELEASES = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
_URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com\b")
_ARCH = {
    "amd64": "amd64", "x86_64": "amd64",
    "arm64": "arm64", "aarch64": "arm64",
    "x86": "386", "i386": "386", "i686": "386",
    "armv7l": "arm", "armv6l": "arm", "arm": "arm",
}
DNS_GRACE_SECONDS = 6
_IS_WINDOWS = sys.platform.startswith("win")


def download_url(system: str, machine: str) -> str:
    os_name = {"windows": "windows", "linux": "linux"}.get(system.lower())
    if os_name is None:
        raise RuntimeError(f"Hệ điều hành chưa hỗ trợ: {system}")
    arch = _ARCH.get(machine.lower())
    if arch is None:
        raise RuntimeError(f"Kiến trúc CPU chưa hỗ trợ: {machine}")
    suffix = ".exe" if os_name == "windows" else ""
    return f"{RELEASES}cloudflared-{os_name}-{arch}{suffix}"


def find_tunnel_url(line: str) -> str | None:
    match = _URL_RE.search(line)
    return match.group(0) if match else None


class Tunnel:
    def __init__(self, bin_dir: Path) -> None:
        self.bin_dir = Path(bin_dir)
        self.url: str | None = None
        self._proc: subprocess.Popen | None = None

    def ensure_binary(self, on_progress=lambda text: None) -> Path:
        found = shutil.which("cloudflared")
        if found:
            return Path(found)
        path = self.bin_dir / ("cloudflared.exe" if _IS_WINDOWS else "cloudflared")
        if path.exists():
            return path

        url = download_url(platform.system(), platform.machine())
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        on_progress("Đang tải công cụ Cloudflare (chỉ lần đầu)...")
        with urllib.request.urlopen(url, timeout=30) as resp, open(part, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done, last_pct = 0, -1
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                pct = done * 100 // total if total else -1
                if pct != last_pct and pct >= 0:
                    last_pct = pct
                    on_progress(f"Đang tải công cụ Cloudflare (chỉ lần đầu)... {pct}%")
        if not _IS_WINDOWS:
            os.chmod(part, 0o755)
        os.replace(part, path)
        return path

    def start(self, port: int, on_progress=lambda text: None, timeout: float = 60) -> str:
        exe = self.ensure_binary(on_progress)
        on_progress("Đang tạo link Cloudflare...")
        self._proc = subprocess.Popen(
            [str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0,
        )
        proc = self._proc
        found: dict[str, str] = {}
        registered = threading.Event()
        recent: collections.deque[str] = collections.deque(maxlen=20)

        def reader() -> None:
            # keeps draining output for the tunnel's whole life so the pipe never fills
            for line in proc.stdout:
                recent.append(line.rstrip())
                url = find_tunnel_url(line)
                if url and "url" not in found:
                    found["url"] = url
                if "Registered tunnel connection" in line:
                    registered.set()
            registered.set()

        threading.Thread(target=reader, name="cloudflared-log", daemon=True).start()
        ok = registered.wait(timeout)
        if not ok or proc.poll() is not None or "url" not in found:
            self.stop()
            tail = "\n".join(list(recent)[-5:])
            raise RuntimeError(f"Không tạo được link Cloudflare.\n{tail}".strip())

        time.sleep(DNS_GRACE_SECONDS)  # let the new hostname become resolvable
        self.url = found["url"]
        return self.url

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        self.url = None
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
