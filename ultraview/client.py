"""Viewer side: WebSocket client that receives frames and sends input."""

from __future__ import annotations

import asyncio
import io
import logging
import socket
import threading

from PIL import Image
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from .protocol import decode, encode, normalize_target

log = logging.getLogger(__name__)

MSG_INVALID_TARGET = "Link hoặc IP không hợp lệ"
MSG_LOST = "Mất kết nối với máy kia"
MSG_NO_REPLY = "Máy kia không phản hồi"
REASONS = {
    "password": "Sai mật khẩu",
    "busy": "Máy kia đang bị người khác xem",
    "locked": "Tạm khoá do nhập sai nhiều lần, thử lại sau 1 phút",
}
_ACK = encode({"type": "ack"})


def describe_error(exc: BaseException) -> str:
    if isinstance(exc, socket.gaierror):
        return "không tìm thấy địa chỉ (link sai, hoặc link mới tạo chưa sẵn sàng)"
    if isinstance(exc, ConnectionRefusedError):
        return "máy kia chưa bật chia sẻ"
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "hết thời gian chờ"
    if isinstance(exc, InvalidStatus):
        return f"máy chủ trả về lỗi {exc.response.status_code} (link đã hết hạn?)"
    return str(exc) or exc.__class__.__name__


class ViewerClient:
    def __init__(
        self,
        target: str,
        password: str,
        on_frame,
        on_status,
        on_closed,
        retries: int = 15,
        retry_delay: float = 4.0,
        on_connected=lambda info: None,
    ) -> None:
        self.target = target
        self.password = password
        self.on_frame = on_frame
        self.on_status = on_status
        self.on_closed = on_closed
        self.on_connected = on_connected
        self.retries = retries
        self.retry_delay = retry_delay
        self.control = False
        self.remote_size: tuple[int, int] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue | None = None
        self._ws = None
        self._connected = False
        self._closing = threading.Event()
        self._closed_lock = threading.Lock()
        self._closed_reported = False

    # ---- public API (any thread) ----------------------------------------

    def start(self) -> None:
        threading.Thread(target=self._run, name="ultraview-viewer", daemon=True).start()

    def send_input(self, msg: dict) -> None:
        loop, queue = self._loop, self._queue
        if not self._connected or loop is None or queue is None or self._closing.is_set():
            return
        try:
            loop.call_soon_threadsafe(queue.put_nowait, msg)
        except RuntimeError:  # loop already closed
            pass

    def set_quality(self, name: str) -> None:
        self.send_input({"type": "settings", "quality": name})

    def close(self) -> None:
        self._closing.set()
        loop, ws = self._loop, self._ws
        if loop is not None and ws is not None:
            try:
                loop.call_soon_threadsafe(lambda: asyncio.ensure_future(ws.close()))
            except RuntimeError:
                pass

    # ---- internals (client thread) --------------------------------------

    def _status(self, text: str) -> None:
        try:
            self.on_status(text)
        except Exception:  # noqa: BLE001
            log.exception("status callback failed")

    def _report_closed(self, reason: str | None) -> None:
        with self._closed_lock:
            if self._closed_reported:
                return
            self._closed_reported = True
        self._connected = False
        try:
            self.on_closed(reason)
        except Exception:  # noqa: BLE001
            log.exception("closed callback failed")

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._main())
        except Exception as exc:  # noqa: BLE001
            log.exception("viewer crashed")
            self._report_closed(f"Lỗi: {exc}")
        finally:
            loop.close()

    async def _main(self) -> None:
        self._queue = asyncio.Queue()
        try:
            url = normalize_target(self.target)
        except ValueError:
            self._report_closed(MSG_INVALID_TARGET)
            return

        ws = await self._connect(url)
        if ws is None:
            return
        self._ws = ws
        try:
            if self._closing.is_set():
                return
            if await self._auth(ws):
                await self._stream(ws)
        finally:
            await ws.close()
            self._report_closed(None if self._closing.is_set() else MSG_LOST)

    async def _sleep(self, seconds: float) -> None:
        end = asyncio.get_running_loop().time() + seconds
        while not self._closing.is_set():
            left = end - asyncio.get_running_loop().time()
            if left <= 0:
                return
            await asyncio.sleep(min(left, 0.1))

    async def _connect(self, url: str):
        last: BaseException | None = None
        for attempt in range(self.retries + 1):
            if self._closing.is_set():
                self._report_closed(None)
                return None
            self._status("Đang kết nối...")
            try:
                return await connect(
                    url,
                    compression=None,
                    max_size=16 * 2**20,
                    open_timeout=15,
                    ping_interval=20,
                    ping_timeout=20,
                )
            except (OSError, asyncio.TimeoutError, TimeoutError, InvalidHandshake) as exc:
                last = exc
                log.info("connect attempt %d failed: %r", attempt + 1, exc)
                if attempt < self.retries:
                    self._status(f"Chưa kết nối được, đang thử lại ({attempt + 1}/{self.retries})...")
                    await self._sleep(self.retry_delay)
        self._report_closed(f"Không kết nối được: {describe_error(last)}")
        return None

    async def _auth(self, ws) -> bool:
        try:
            await ws.send(encode({"type": "auth", "password": self.password}))
            reply = decode(await asyncio.wait_for(ws.recv(), 15))
        except (asyncio.TimeoutError, ValueError, ConnectionClosed):
            self._report_closed(MSG_NO_REPLY)
            return False
        if reply.get("type") == "auth_ok":
            self.control = bool(reply.get("control"))
            self.remote_size = (int(reply.get("width", 0)), int(reply.get("height", 0)))
            self._connected = True
            self._status("Đã kết nối")
            try:
                self.on_connected(reply)
            except Exception:  # noqa: BLE001
                log.exception("connected callback failed")
            return True
        reason = reply.get("reason")
        self._report_closed(REASONS.get(reason, f"Máy kia từ chối kết nối ({reason})"))
        return False

    async def _stream(self, ws) -> None:
        queue = self._queue

        async def receiver() -> None:
            async for data in ws:
                if isinstance(data, str):
                    continue
                try:
                    img = Image.open(io.BytesIO(data))
                    img.load()
                    self.on_frame(img)
                except Exception:  # noqa: BLE001
                    log.exception("bad frame")
                await ws.send(_ACK)

        async def sender() -> None:
            while True:
                msg = await queue.get()
                await ws.send(encode(msg))

        tasks = [asyncio.ensure_future(receiver()), asyncio.ensure_future(sender())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
