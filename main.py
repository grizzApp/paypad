"""PayPad desktop entry point. Native desktop entry point."""
import argparse
import os
import signal
import sys
import tomllib
from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from controllers.history_controller import HistoryController
from controllers.app_controller import AppController
from services.clipboard_service import ClipboardService
from services.ipc_service import IpcError, IpcService
from services.tray_service import TrayService
from ui.main_window import MainWindow
from ui.theme import RESOURCES, apply_theme


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PayPad — local API scratchpad")
    with Path(__file__).with_name("pyproject.toml").open("rb") as metadata:
        version = tomllib.load(metadata)["project"]["version"]
    parser.add_argument("--version", action="version", version=f"PayPad {version}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--toggle", action="store_true", help="Toggle the existing shell (for KDE shortcut)")
    group.add_argument("--inspector", action="store_true", help="Open Inspector and read clipboard once when active")
    group.add_argument("--runner", action="store_true", help="Open HTTP Runner")
    args = parser.parse_args(argv)
    command = "toggle" if args.toggle else "inspector" if args.inspector else "runner" if args.runner else "activate"
    os.umask(0o077)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("PayPad")
    app.setApplicationVersion(version)
    app.setOrganizationName("PayPad")
    app.setDesktopFileName("paypad")
    app.setQuitOnLastWindowClosed(False)
    apply_theme(app)
    try:
        ipc = IpcService()
        if not ipc.start(command):
            return 0
    except (IpcError, OSError):
        print("PayPad: cannot establish private local activation; check runtime directory and existing instance.", file=sys.stderr)
        return 1
    window = MainWindow()
    tray = TrayService(QIcon(str(RESOURCES / "icons/paypad.svg")))
    clipboard = ClipboardService(lambda: app.clipboard().text())
    controller = AppController(app, window, clipboard, tray, ipc)
    controller.history = HistoryController(controller)
    tray.action_requested.connect(controller.tray_action)
    app.aboutToQuit.connect(controller.quit)
    app.aboutToQuit.connect(ipc.close)
    app.aboutToQuit.connect(tray.close)
    # Let Python handle termination while Qt's event loop is running.
    heartbeat = QTimer()
    heartbeat.start(250)
    heartbeat.timeout.connect(lambda: None)
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda number, frame: controller.quit())
    QTimer.singleShot(0, lambda: controller.activate(command))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
