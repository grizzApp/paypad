"""Tray lifecycle; availability is rechecked before hiding the window."""
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon


class TrayService(QObject):
    action_requested = pyqtSignal(str)

    def __init__(self, icon: QIcon) -> None:
        super().__init__()
        self.icon = QSystemTrayIcon(icon, self)
        self.icon.setToolTip("PayPad — local API scratchpad")
        self.menu = QMenu()
        for title, command in (
            ("Show", "show"), ("Inspector", "inspector"),
            ("Runner", "runner"), ("Preferences", "preferences"),
            ("Clear Session Token", "clear_session"), ("Quit", "quit"),
        ):
            if command == "quit":
                self.menu.addSeparator()
            action = self.menu.addAction(title)
            action.triggered.connect(lambda checked=False, command=command: self.action_requested.emit(command))
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.icon.show()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.action_requested.emit("toggle")

    def available(self) -> bool:
        available = QSystemTrayIcon.isSystemTrayAvailable()
        if available and not self.icon.isVisible():
            self.icon.show()
        return available and self.icon.isVisible()

    def close(self) -> None:
        self.icon.hide()
        self.menu.close()
