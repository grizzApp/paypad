"""Coordinate explicit activation, clipboard proof of concept and shutdown."""
from typing import Protocol

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QApplication

from controllers.request_controller import RequestController
from controllers.inspector_controller import InspectorController
from services.clipboard_service import ClipboardService
from services.ipc_service import IpcService
from ui.main_window import MainWindow
from ui.shortcuts import install_shortcuts


class Tray(Protocol):
    def available(self) -> bool: ...
    def close(self) -> None: ...


class AppController(QObject):
    def __init__(self, app: QApplication, window: MainWindow, clipboard: ClipboardService,
                 tray: Tray, ipc: IpcService | None = None) -> None:
        super().__init__(window)
        self.app, self.window = app, window
        self.clipboard, self.tray, self.ipc = clipboard, tray, ipc
        self.inspector = InspectorController(window, lambda text: app.clipboard().setText(text))
        self.runner = RequestController(window, lambda text: app.clipboard().setText(text))
        self.inspector.runner = self.runner
        self._pending_clipboard = False
        self._quitting = False
        self._activation_timeout = QTimer(self)
        self._activation_timeout.setSingleShot(True)
        self._activation_timeout.setInterval(1500)
        self._activation_timeout.timeout.connect(self._activation_expired)
        window.became_active.connect(self._on_active)
        window.close_requested.connect(self.close_requested)
        window.inspector.read_requested.connect(self.read_clipboard)
        self.shortcuts = install_shortcuts(window, {
            "clipboard": self.read_clipboard, "dismiss": self.dismiss, "quit": self.quit,
        })
        if ipc is not None:
            ipc.activation_requested.connect(self.activate)

    def activate(self, command: str = "activate") -> None:
        if self._quitting:
            return
        if (command == "toggle" and self.window.isVisible()
                and self.window.isActiveWindow() and not self.window.isMinimized()):
            self.dismiss()
            return
        read_clipboard = command in {"activate", "toggle", "inspector"}
        if command == "runner":
            self.window.select_workspace(1)
        elif read_clipboard:
            self.window.select_workspace(0)
        self._pending_clipboard = read_clipboard
        if read_clipboard:
            self._activation_timeout.start()
        else:
            self._activation_timeout.stop()
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        # Qt asks the compositor; Wayland may decline unsolicited focus.
        self.window.activateWindow()
        if self.window.isActiveWindow():
            self._on_active()

    def _on_active(self) -> None:
        if self._pending_clipboard and self.window.isVisible() and self.window.isActiveWindow():
            self._pending_clipboard = False
            self._activation_timeout.stop()
            self.read_clipboard()

    def _activation_expired(self) -> None:
        self._pending_clipboard = False
        self.window.show_status("Focus not granted. Click the window, then Read clipboard or paste manually.")

    def read_clipboard(self) -> None:
        self._pending_clipboard = False
        self._activation_timeout.stop()
        self.window.select_workspace(0)
        result = self.clipboard.read(
            active=self.window.isVisible() and self.window.isActiveWindow(),
            dirty=self.window.inspector.dirty,
        )
        if result.text is not None:
            self.window.inspector.source.setPlainText(result.text)
        self.window.show_status(result.status)

    def dismiss(self) -> None:
        if self.window.dismiss_popup():
            return
        self._pending_clipboard = False
        self._activation_timeout.stop()
        if self.tray.available():
            self.window.hide()
        else:
            self.window.show_status("Tray unavailable. Close the window or press Ctrl+Q to quit.")

    def close_requested(self) -> None:
        if self.tray.available():
            self.dismiss()
        else:
            self.quit()

    def tray_action(self, command: str) -> None:
        if command == "quit":
            self.quit()
        elif command == "preferences":
            self.activate("show")
            self.window.show_preferences()
        elif command == "clear_session":
            self.runner.session.values.pop("TOKEN", None)
            self.inspector.bearer = ""
            self.window.show_status("Session token cleared.")
        else:
            self.activate(command)

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._pending_clipboard = False
        self._activation_timeout.stop()
        self.tray.close()
        if self.ipc is not None:
            self.ipc.close()
        self.runner.close()
        if hasattr(self,"history"):
            self.history.close()
        self.window.finish_close()
        self.inspector.close()
        self.app.quit()
