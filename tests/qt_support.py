"""Offline Qt test harness: offscreen only, synthetic clipboard providers only."""
import os
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme import apply_theme

APP = QApplication.instance() or QApplication(["paypad-test"])
APP.setQuitOnLastWindowClosed(False)
apply_theme(APP)


def wait_until(predicate, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError("Timed out waiting for Qt condition")
        QTest.qWait(10)


class FakeTray:
    def __init__(self, available: bool = True) -> None:
        self.enabled = available
        self.closed = False

    def available(self) -> bool:
        return self.enabled

    def close(self) -> None:
        self.closed = True
