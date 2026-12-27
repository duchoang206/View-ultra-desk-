"""Host side: a WebSocket server that streams the screen and accepts input."""

from __future__ import annotations

import asyncio
import hmac
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from .capture import ScreenCapturer
from .inputctl import InputDispatcher, make_backend
from .protocol import DEFAULT_PORT, MAX_IN_FLIGHT, TARGET_FPS, decode, encode

log = logging.getLogger(__name__)

MAX_FAILS = 5
AUTH_TIMEOUT = 10

STATUS_CONNECTED = "Có người đang xem màn hình của bạn"
STATUS_DISCONNECTED = "Người xem đã ngắt kết nối"
STATUS_WRONG = "Có người nhập sai mật khẩu"
STATUS_LOCKED = "Nhập sai quá nhiều lần — tạm khoá {s} giây"
STATUS_NO_CONTROL = "Không điều khiển được máy này ({e}) — chỉ cho xem"


def default_dispatcher(monitor: dict) -> InputDispatcher:
    return InputDispatcher(make_backend(), monitor)


class HostServer:
    def __init__(
        self,
        password: str,
        port: int = DEFAULT_PORT,
        capturer_factory=ScreenCapturer,
        dispatcher_factory=default_dispatcher,
        on_status=lambda text: None,
        lock_seconds: float = 60,
        bind: str = "0.0.0.0",
    ) -> None:
        self.password = password
        self.port = port
        self._capturer_factory = capturer_factory
        self._dispatcher_factory = dispatcher_factory
        self._on_status = on_status
        self._lock_seconds = lock_seconds
        self._bind = bind
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._server = None
        self._busy = False
        self._fails = 0
        self._locked_until = 0.0

    # ---- lifecycle -------------------------------------------------------

    def start(self) -> None:
        ready = threading.Event()
        error: list[BaseException] = []

        def run() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop

            async def open_server():
                # serve() needs a running loop, so build it inside a coroutine
                return await serve(
                    self._handler,
                    self._bind,
                    self.port,
                    compression=None,
                    max_size=2**20,
                    process_request=self._process_request,
                )

            try:
                self._server = loop.run_until_complete(open_server())
            except BaseException as exc:  # noqa: BLE001
                error.append(exc)
                ready.set()
                loop.close()
                return
            self.port = self._server.sockets[0].getsockname()[1]
            ready.set()
            try:
                loop.run_forever()
            finally:
                self._server.close()
                loop.run_until_complete(self._server.wait_closed())
                loop.close()

        self._thread = threading.Thread(target=run, name="ultraview-host", daemon=True)
        self._thread.start()
        ready.wait()
        if error:
            raise error[0]

    def stop(self) -> None:
        loop, thread = self._loop, self._thread
        if loop is None or thread is None:
            return
        if not loop.is_closed():
            loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=5)
        self._loop = self._thread = None

    # ---- connection handling --------------------------------------------

    def _status(self, text: str) -> None:
        try:
            self._on_status(text)
        except Exception:  # noqa: BLE001
            log.exception("status callback failed")

    @staticmethod
    def _process_request(connection, request):
        if "upgrade" not in request.headers.get("Connection", "").lower():
            return connection.respond(HTTPStatus.OK, "UltraView host is running\n")
        return None

    @staticmethod
    async def _fail(ws, reason: str) -> None:
        try:
            await ws.send(encode({"type": "auth_fail", "reason": reason}))
            await ws.close()
        except ConnectionClosed:
            pass

    async def _handler(self, ws) -> None:
        try:
            raw = await asyncio.wait_for(ws.recv(), AUTH_TIMEOUT)
            msg = decode(raw) if isinstance(raw, str) else {}
        except (asyncio.TimeoutError, ValueError, ConnectionClosed):
            return
        if msg.get("type") != "auth":
            await self._fail(ws, "protocol")
            return

        now = time.monotonic()
        if now < self._locked_until:
            await self._fail(ws, "locked")
            return
        given = str(msg.get("password", "")).encode()
        if not hmac.compare_digest(given, self.password.encode()):
            self._fails += 1
            if self._fails >= MAX_FAILS:
                self._fails = 0
                self._locked_until = now + self._lock_seconds
                self._status(STATUS_LOCKED.format(s=int(self._lock_seconds)))
            else:
                self._status(STATUS_WRONG)
            await self._fail(ws, "password")
            return
        if self._busy:
            await self._fail(ws, "busy")
            return

        self._fails = 0
        self._busy = True
        try:
            await self._session(ws)
        finally:
            self._busy = False
            self._status(STATUS_DISCONNECTED)

    async def _session(self, ws) -> None:
        loop = asyncio.get_running_loop()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ultraview-capture")
        dispatcher = None
        try:
            try:
                capturer = await loop.run_in_executor(executor, self._capturer_factory)
            except Exception as exc:  # noqa: BLE001
                log.exception("screen capture unavailable")
                await self._fail(ws, f"capture: {exc}")
                return

            if self._dispatcher_factory is not None:
                try:
                    dispatcher = self._dispatcher_factory(capturer.monitor)
                except Exception as exc:  # noqa: BLE001
                    log.exception("input control unavailable")
                    self._status(STATUS_NO_CONTROL.format(e=exc))

            mon = capturer.monitor
            await ws.send(encode({
                "type": "auth_ok",
                "width": mon["width"],
                "height": mon["height"],
                "control": dispatcher is not None,
            }))
            self._status(STATUS_CONNECTED)

            in_flight = 0
            acked = asyncio.Event()

            async def sender() -> None:
                nonlocal in_flight
                interval = 1.0 / TARGET_FPS
                while True:
                    started = loop.time()
                    while in_flight >= MAX_IN_FLIGHT:
                        acked.clear()
                        await acked.wait()
                    frame = await loop.run_in_executor(executor, capturer.grab)
                    if frame is not None:
                        await ws.send(frame)
                        in_flight += 1
                    await asyncio.sleep(max(interval - (loop.time() - started), 0.001))

            async def receiver() -> None:
                nonlocal in_flight
                async for raw in ws:
                    if not isinstance(raw, str):
                        continue
                    try:
                        msg = decode(raw)
                    except ValueError:
                        continue
                    kind = msg.get("type")
                    if kind == "ack":
                        in_flight = max(0, in_flight - 1)
                        acked.set()
                    elif kind == "settings":
                        # run on the capture thread so it never races grab()
                        executor.submit(capturer.set_quality, msg.get("quality"))
                    elif dispatcher is not None:
                        dispatcher.handle(msg)

            tasks = [asyncio.ensure_future(sender()), asyncio.ensure_future(receiver())]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            if dispatcher is not None:
                dispatcher.release_all()
            executor.shutdown(wait=False)
