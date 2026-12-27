"""Headless end-to-end check: real screen -> Cloudflare tunnel -> viewer client.

Run from the repo root:  python scripts/e2e_tunnel_check.py
Exits non-zero if no frame arrives through the tunnel.
"""

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ultraview.capture import ScreenCapturer  # noqa: E402
from ultraview.client import ViewerClient  # noqa: E402
from ultraview.host import HostServer  # noqa: E402
from ultraview.inputctl import enable_dpi_awareness  # noqa: E402
from ultraview.protocol import new_password  # noqa: E402
from ultraview.tunnel import Tunnel  # noqa: E402


class AlwaysSendCapturer(ScreenCapturer):
    """Disables "skip unchanged frames" so we measure worst-case throughput."""

    def grab(self):
        self._last = None
        return super().grab()


def main() -> int:
    enable_dpi_awareness()
    password = new_password()
    host = HostServer(password, port=0, bind="127.0.0.1", capturer_factory=AlwaysSendCapturer,
                      dispatcher_factory=None, on_status=print)
    host.start()
    tunnel = Tunnel(ROOT / "bin")
    frames, sizes, closed = [], [], []
    try:
        url = tunnel.start(host.port, on_progress=print)
        print("link:", url)
        done = threading.Event()

        def on_frame(img):
            frames.append(time.monotonic())
            sizes.append(img.size)

        def on_closed(reason):
            closed.append(reason)
            done.set()

        client = ViewerClient(url, password, on_frame, print, on_closed)
        start = time.monotonic()
        client.start()
        while not frames and time.monotonic() - start < 90 and not done.is_set():
            time.sleep(0.2)
        if frames:
            first = frames[0] - start
            time.sleep(10)
            n = len(frames)
            print(f"first frame after {first:.1f}s; {n} frames in ~10s (~{n / 10:.1f} fps); size {sizes[-1]}")
        client.close()
        done.wait(5)
        print("closed:", closed)
    finally:
        tunnel.stop()
        host.stop()
    return 0 if frames else 1


if __name__ == "__main__":
    sys.exit(main())
