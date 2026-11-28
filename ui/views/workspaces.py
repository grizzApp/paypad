"""Inspector workspace and deferred Runner and History views."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)

from ui.theme import COMPONENT_GAP, code_font


def muted_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("muted", True)
    label.setWordWrap(True)
    return label


class InspectorView(QWidget):
    read_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COMPONENT_GAP)
        toolbar = QFrame()
        toolbar.setObjectName("clipboardBar")
        actions = QHBoxLayout(toolbar)
        actions.setContentsMargins(12, 2, 4, 2)
        state = muted_label("Waiting for clipboard input")
        self.state = state
        state.setWordWrap(False)
        actions.addWidget(state)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Inspector output format")
        self.action = QPushButton()
        self.pin = QPushButton("Pin")
        for control in (self.mode, self.action, self.pin):
            actions.addWidget(control)
            control.hide()
        actions.addStretch()
        self.read_button = QPushButton("Read clipboard")
        self.read_button.setToolTip("Read once when active · Ctrl+Shift+V")
        self.read_button.clicked.connect(self.read_requested.emit)
        actions.addWidget(self.read_button)
        layout.addWidget(toolbar)
        self.details = muted_label("")
        self.details.hide()
        layout.addWidget(self.details)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(COMPONENT_GAP)
        self.source = QPlainTextEdit()
        self.source.setAccessibleName("Inspector source")
        self.source.setPlaceholderText("Paste input…")
        self.source.setFont(code_font())
        output = QPlainTextEdit()
        output.setAccessibleName("Inspector output")
        output.setReadOnly(True)
        output.setPlaceholderText("No output")
        output.setFont(code_font())
        self.output = output
        for title, editor in (("SOURCE", self.source), ("OUTPUT", output)):
            pane = QWidget()
            column = QVBoxLayout(pane)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(4)
            header = QHBoxLayout()
            label = muted_label(title)
            label.setWordWrap(False)
            header.addWidget(label)
            header.addStretch()
            action = QPushButton("Clear" if editor is self.source else "Copy")
            action.setProperty("quiet", True)
            if editor is self.source:
                action.setAccessibleName("Clear source")
                action.clicked.connect(self.clear)
            else:
                action.setEnabled(False)
                self.copy = action
                action.setToolTip("Copy output · Ctrl+Shift+C")
            header.addWidget(action)
            column.addLayout(header)
            column.addWidget(editor, 1)
            splitter.addWidget(pane)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([400, 400])
        layout.addWidget(splitter, 1)

    @property
    def dirty(self) -> bool:
        return not self.source.document().isEmpty()

    def clear(self) -> None:
        self.source.clear()
        self.source.setFocus()


class HistoryView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COMPONENT_GAP)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search history")
        self.search.setPlaceholderText("Search history · Ctrl+K")
        layout.addWidget(self.search)
