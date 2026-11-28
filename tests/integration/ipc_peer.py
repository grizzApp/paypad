"""Independent-process IPC fixture. Never reads a clipboard or starts HTTP."""
import sys

from PyQt6.QtCore import QCoreApplication, QTimer

from services.ipc_service import IpcService

app = QCoreApplication(["ipc-test-peer"])
ipc = IpcService()
primary = ipc.start("runner")
print("primary" if primary else "secondary", flush=True)
if primary:
    ipc.activation_requested.connect(lambda command: print(command, flush=True))
    app.aboutToQuit.connect(ipc.close)
    QTimer.singleShot(4000, app.quit)
    sys.exit(app.exec())
