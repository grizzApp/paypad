"""Native frameless desktop shell; lifecycle decisions belong to the controller."""
from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QIcon, QMouseEvent
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QDialogButtonBox, QFrame,
    QFormLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget, QToolButton,
)

from ui.theme import (
    COMPONENT_GAP, DEFAULT_SIZE, FOOTER_HEIGHT, MINIMUM_SIZE,
    OUTER_PADDING, RESOURCES, SECTION_GAP,
)
from ui.views.workspaces import HistoryView, InspectorView, muted_label
from ui.views.runner import RunnerView
from ui.widgets.title_bar import TitleBar


class MainWindow(QMainWindow):
    close_requested = pyqtSignal()
    became_active = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._quitting = False
        self._preferences: QDialog | None = None
        self.setWindowTitle("PayPad")
        self.setWindowIcon(QIcon(str(RESOURCES / "icons/paypad.svg")))
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.resize(*DEFAULT_SIZE)
        self.setMinimumSize(*MINIMUM_SIZE)
        shell = QFrame()
        shell.setObjectName("shell")
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.title_bar = TitleBar(self)
        layout.addWidget(self.title_bar)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(OUTER_PADDING, OUTER_PADDING, OUTER_PADDING, OUTER_PADDING)
        body_layout.setSpacing(SECTION_GAP)
        navigation = QHBoxLayout()
        navigation.setSpacing(COMPONENT_GAP)
        segment = QFrame()
        segment.setObjectName("segments")
        items = QHBoxLayout(segment)
        items.setContentsMargins(3, 3, 3, 3)
        items.setSpacing(2)
        navigation.addWidget(segment)
        self.nav_group = QButtonGroup(self)
        for index, title in enumerate(("Inspector", "HTTP Runner", "History")):
            button = QPushButton(title)
            button.setCheckable(True)
            button.setToolTip(f"{title} · Ctrl+{index + 1}")
            self.nav_group.addButton(button, index)
            items.addWidget(button)
        navigation.addStretch()
        navigation.addWidget(muted_label("Ctrl+1 / 2 / 3"))
        preferences = QToolButton()
        preferences.setFixedSize(32, 32)
        preferences.setIcon(QIcon(str(RESOURCES / "icons/preferences.svg")))
        preferences.setAccessibleName("Preferences")
        preferences.setToolTip("Preferences · Ctrl+,")
        preferences.clicked.connect(self.show_preferences)
        navigation.addWidget(preferences)
        body_layout.addLayout(navigation)
        self.stack = QStackedWidget()
        self.inspector = InspectorView()
        self.runner = RunnerView()
        self.history = HistoryView()
        for workspace in (self.inspector, self.runner, self.history):
            self.stack.addWidget(workspace)
        body_layout.addWidget(self.stack, 1)
        self.nav_group.idClicked.connect(self.select_workspace)
        layout.addWidget(body, 1)
        footer = QFrame()
        footer.setObjectName("footer")
        footer.setFixedHeight(FOOTER_HEIGHT)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(OUTER_PADDING, 0, OUTER_PADDING, 0)
        self.hints = muted_label("")
        footer_layout.addWidget(self.hints, 1)
        self.phase_state = muted_label("Ready")
        footer_layout.addWidget(self.phase_state)
        layout.addWidget(footer)
        self.setCentralWidget(shell)
        self.select_workspace(0)
        self.inspector.source.setFocus()
        # An application event filter also sees mouse events sent to edge children.
        QApplication.instance().installEventFilter(self)

    def select_workspace(self, index: int) -> None:
        if index not in range(self.stack.count()):
            return
        self.stack.setCurrentIndex(index)
        self.nav_group.button(index).setChecked(True)
        self.hints.setText((
            "Ctrl+V  Paste      Ctrl+Shift+V  Read clipboard      Esc  Dismiss",
            "Ctrl+L  URL      Ctrl+Enter  Send / Cancel      Ctrl+Shift+E  Export",
            "Ctrl+K Search      Ctrl+1/2/3  Workspace      Ctrl+Q  Quit",
        )[index])

    def show_status(self, text: str) -> None:
        self.hints.setText(text)
        self.hints.setToolTip(text)

    def show_preferences(self) -> None:
        if self._preferences is None:
            dialog = QDialog(self)
            dialog.setWindowTitle("PayPad Preferences")
            dialog.setMinimumWidth(380)
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(16,16,16,16)
            layout.setSpacing(12)
            if hasattr(self,"history_settings"):
                form=QFormLayout()
                form.setHorizontalSpacing(16)
                form.setVerticalSpacing(8)
                self.history_settings.preferences(form)
                layout.addLayout(form)
            else:
                layout.addWidget(muted_label("Local session"))
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            self._preferences = dialog
        self._preferences.show()
        self._preferences.raise_()

    def dismiss_popup(self) -> bool:
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
            return True
        if self._preferences is not None and self._preferences.isVisible():
            self._preferences.reject()
            return True
        return False

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            self.became_active.emit()
        return super().event(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (event.type() == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent)
                and isinstance(watched, QWidget) and watched.window() is self
                and event.button() == Qt.MouseButton.LeftButton and not self.isMaximized()):
            pos = self.mapFromGlobal(event.globalPosition().toPoint())
            edges = Qt.Edge(0)
            margin = 6
            if pos.x() < margin:
                edges |= Qt.Edge.LeftEdge
            elif pos.x() >= self.width() - margin:
                edges |= Qt.Edge.RightEdge
            if pos.y() < margin:
                edges |= Qt.Edge.TopEdge
            elif pos.y() >= self.height() - margin:
                edges |= Qt.Edge.BottomEdge
            handle = self.windowHandle()
            if edges and handle is not None and handle.startSystemResize(edges):
                return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._quitting:
            event.accept()
        else:
            event.ignore()
            self.close_requested.emit()
            if self._quitting:
                event.accept()

    def finish_close(self) -> None:
        self._quitting = True
        self.inspector.source.clear()
        self.runner.url.clear()
        self.history.search.clear()
        if self._preferences is not None:
            self._preferences.close()
        self.hide()
        self.close()
