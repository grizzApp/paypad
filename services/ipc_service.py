"""Per-user local activation, serialized startup and safe stale socket recovery."""
import os
from pathlib import Path
import stat
import time

from PyQt6.QtCore import QObject, QLockFile, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

COMMANDS = {b"activate\n", b"toggle\n", b"inspector\n", b"runner\n"}


class IpcError(RuntimeError):
    """Local instance coordination could not be established safely."""


def runtime_directory() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR", f"/tmp/paypad-runtime-{os.getuid()}"))
    if not base.is_dir():
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = base.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise IpcError("A private, user-owned runtime directory is required.")
    directory = base / "paypad"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise IpcError("PayPad runtime directory must be private and user-owned.")
    return directory


class IpcService(QObject):
    activation_requested = pyqtSignal(str)

    def __init__(self, directory: Path | None = None) -> None:
        super().__init__()
        directory = directory if directory is not None else runtime_directory()
        self._socket_path = str(directory / "instance.sock")
        self._lock = QLockFile(str(directory / "instance.lock"))
        # A live process must never lose its lock merely because it is old.
        self._lock.setStaleLockTime(0)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)
        self._clients: set[QLocalSocket] = set()
        self._primary = False

    def start(self, command: str = "activate") -> bool:
        payload = (command + "\n").encode("ascii")
        if payload not in COMMANDS:
            raise IpcError("Unknown activation command.")
        deadline = time.monotonic() + 2.0
        while True:
            if self._lock.tryLock(0):
                # Only the lock owner can remove a stale listening endpoint.
                QLocalServer.removeServer(self._socket_path)
                if not self._server.listen(self._socket_path):
                    self._lock.unlock()
                    raise IpcError("Unable to listen on the local activation socket.")
                self._primary = True
                return True
            client = QLocalSocket()
            client.connectToServer(self._socket_path)
            if client.waitForConnected(100):
                client.write(payload)
                if not client.waitForBytesWritten(500):
                    client.abort()
                    raise IpcError("Unable to deliver the activation command.")
                client.disconnectFromServer()
                return False
            client.abort()
            if time.monotonic() >= deadline:
                raise IpcError("Existing instance is unavailable. Try again after it exits.")
            time.sleep(0.025)

    def _accept(self) -> None:
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            if len(self._clients) >= 16:
                client.abort()
                client.deleteLater()
                continue
            client.setReadBufferSize(65)
            self._clients.add(client)
            client.readyRead.connect(lambda client=client: self._read(client))
            client.disconnected.connect(lambda client=client: self._drop(client))
            timeout = QTimer(client)
            timeout.setSingleShot(True)
            timeout.timeout.connect(client.abort)
            timeout.start(1000)
            if client.bytesAvailable():
                self._read(client)

    def _read(self, client: QLocalSocket) -> None:
        if client.bytesAvailable() > 64:
            client.abort()
            return
        if not client.canReadLine():
            return
        payload = bytes(client.readAll())
        if payload in COMMANDS:
            self.activation_requested.emit(payload.decode("ascii").strip())
        client.disconnectFromServer()

    def _drop(self, client: QLocalSocket) -> None:
        self._clients.discard(client)
        client.deleteLater()

    def close(self) -> None:
        for client in tuple(self._clients):
            client.abort()
        if self._primary:
            self._server.close()
            QLocalServer.removeServer(self._socket_path)
            self._lock.unlock()
            self._primary = False
