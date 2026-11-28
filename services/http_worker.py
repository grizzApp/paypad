import asyncio
import os
from PyQt6.QtCore import QThread, pyqtSignal
from services.http_service import HttpService, Response


class HttpWorker(QThread):
    finished_request = pyqtSignal(int,object)
    ready = pyqtSignal()
    unavailable = pyqtSignal()

    def __init__(self, factory=HttpService):
        super().__init__()
        self.factory = factory
        self.loop = None
        self.task = None

    def run(self):
        asyncio.run(self._main())

    async def _main(self):
        self.loop = asyncio.get_running_loop()
        self.stop = asyncio.Event()
        try:
            self.service = self.factory()
        except Exception:
            self.unavailable.emit()
            return
        # A private nonblocking pipe wakes the Linux selector even in sessions
        # where sending on asyncio's internal socketpair is restricted.
        self._reader, self._writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self.loop.add_reader(self._reader, os.read, self._reader, 4096)
        self.ready.emit()
        if not self.isInterruptionRequested():
            await self.stop.wait()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)
        try:
            await self.service.close()
        finally:
            self.loop.remove_reader(self._reader)
            os.close(self._reader)
            os.close(self._writer)

    def _schedule(self, callback, *args):
        self.loop.call_soon_threadsafe(callback, *args)
        try:
            os.write(self._writer, b"x")
        except BlockingIOError:
            pass

    def submit(self, serial, draft, deadline=30):
        self._schedule(self._start,serial,draft,deadline)

    def _start(self, serial, draft, deadline):
        async def execute():
            try:
                async with asyncio.timeout(deadline):
                    return await self.service.execute(draft)
            except TimeoutError:
                return Response("Failed","Request timed out.")
            except Exception:
                return Response("Failed","HTTP worker failed.")
        self.task = asyncio.create_task(execute())
        self.task.add_done_callback(lambda task: self.finished_request.emit(
            serial,Response("Cancelled","Request cancelled.") if task.cancelled() else task.result()))

    def cancel(self):
        self._schedule(lambda: self.task and self.task.cancel())

    def close(self):
        self.requestInterruption()
        if self.loop and not self.loop.is_closed() and hasattr(self,"_writer"):
            try:
                self._schedule(self.stop.set)
            except (RuntimeError, OSError):
                pass
        self.wait()
