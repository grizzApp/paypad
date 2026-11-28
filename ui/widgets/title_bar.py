"""Compositor-managed dragging and resizing, without forced screen positioning."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QMouseEvent
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from ui.theme import RESOURCES, TITLE_HEIGHT


class TitleBar(QWidget):
    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setObjectName("titleBar")
        self.setFixedHeight(TITLE_HEIGHT)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 8, 0)
        mark = QLabel()
        mark.setPixmap(window.windowIcon().pixmap(22, 22))
        mark.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(mark)
        identity = QLabel("PayPad")
        identity.setObjectName("appName")
        identity.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(identity)
        layout.addStretch()
        state = QLabel("Local session")
        state.setProperty("muted", True)
        state.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(state)
        for title, icon, callback in (
            ("Minimize", "minimize", window.showMinimized),
            ("Maximize or restore", "maximize", self.toggle_maximized),
            ("Close", "close", window.close),
        ):
            button = QToolButton()
            button.setIcon(QIcon(str(RESOURCES / f"icons/{icon}.svg")))
            button.setFixedSize(32, 32)
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.setObjectName("windowClose" if icon == "close" else icon)
            button.clicked.connect(callback)
            layout.addWidget(button)

    def toggle_maximized(self) -> None:
        window = self.window()
        window.showNormal() if window.isMaximized() else window.showMaximized()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemMove()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)
