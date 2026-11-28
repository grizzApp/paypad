"""Debounce edits and publish only the latest background inspection."""
from concurrent.futures import ThreadPoolExecutor

from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtGui import QKeySequence, QShortcut

from core.parsers.inspector import LIMIT, Result, inspect
from ui.widgets.json_highlighter import JsonHighlighter


class InspectorController(QObject):
    def __init__(self, window, copy_text):
        super().__init__(window)
        self.window = window
        self.view = window.inspector
        self.copy_text = copy_text
        self.result = Result("Empty")
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.version = self.submitted = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.poll)
        self.highlight = JsonHighlighter(None)
        v = self.view
        self.runner = None
        self.mode = "Pretty 2"
        v.source.textChanged.connect(self.changed)
        v.mode.currentTextChanged.connect(self.choose)
        v.copy.clicked.connect(self.copy)
        v.action.clicked.connect(self.stage)
        v.pin.clicked.connect(self.pin)
        for key, callback in (("Ctrl+Shift+F", lambda: self.choose("Pretty 2")),
                              ("Ctrl+Shift+M", lambda: self.choose("Minify")),
                              ("Ctrl+Shift+B", self.use_bearer),
                              ("Ctrl+Shift+C", self.copy), ("Ctrl+Shift+P", self.pin)):
            shortcut = QShortcut(QKeySequence(key), v)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
        self.staged_request = None
        self.session_pin = None
        self.bearer = ""

    def changed(self):
        self.version += 1
        self.result = Result("Empty")
        v = self.view
        self.highlight.setDocument(None)
        v.output.clear()
        v.details.hide()
        v.copy.setEnabled(False)
        for control in (v.mode, v.pin, v.action):
            control.hide()
        v.state.setText("Inspecting…" if not v.source.document().isEmpty() else "Waiting for clipboard input")
        self.timer.start(100)

    def poll(self):
        if self.future is not None:
            if not self.future.done():
                self.timer.start(20)
                return
            result = self.future.result()
            self.future = None
            if self.submitted == self.version:
                self.present(result)
                return
        self.submitted = self.version
        if self.view.source.document().characterCount() > LIMIT + 1:
            self.present(Result("Input", status="Input exceeds 1 MiB.", valid=False))
            return
        self.future = self.pool.submit(inspect, self.view.source.toPlainText(), self.mode)
        self.timer.start(20)

    def present(self, result):
        self.result = result
        v = self.view
        v.state.setText("Waiting for clipboard input" if result.kind == "Empty" else
                        " · ".join(filter(None, (result.kind, result.status))))
        v.state.setWordWrap(len(v.state.text()) > 42)
        modes = []
        if result.valid and result.kind in ("JSON", "Escaped JSON"):
            modes = ["Pretty 2", "Pretty 4", "Minify"]
            if result.kind == "Escaped JSON":
                modes.append("Unescape")
        if result.raw_token:
            modes = ["Payload", "Header", "Raw"]
        v.mode.blockSignals(True)
        v.mode.clear()
        v.mode.addItems(modes)
        if self.mode in modes:
            v.mode.setCurrentText(self.mode)
        v.mode.blockSignals(False)
        v.mode.setVisible(bool(modes))
        output = result.output
        if result.raw_token:
            output = {"Header": result.header, "Payload": result.payload, "Raw": result.raw_token}[v.mode.currentText()]
        v.output.setPlainText(output)
        if result.raw_token:
            v.state.setText("JWT")
            v.details.setText("\n".join(filter(None, (result.status, result.output.replace("\n", "   ")))))
            v.details.show()
        if modes and len(output) < 64000 and v.mode.currentText() != "Raw":
            self.highlight.setDocument(v.output.document())
        v.copy.setEnabled(bool(output))
        v.pin.setVisible(bool(output))
        v.action.setText("Use as Bearer Token" if result.raw_token else "Import request")
        v.action.setVisible(bool(result.raw_token or result.request))

    def choose(self, mode):
        if self.view.mode.findText(mode) >= 0:
            self.mode = mode
            self.changed()

    def copy(self):
        if self.view.copy.isEnabled():
            self.copy_text(self.view.output.toPlainText())

    def pin(self):
        if hasattr(self,"history"):
            self.history.pin(self)
            return
        if not self.view.copy.isEnabled():
            return
        answer = QMessageBox.question(
            self.window, "Pin output for this session?",
            "Keep this output in memory until quit? It may contain credentials. "
            "This replaces the current session pin.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.session_pin = self.view.output.toPlainText()
            self.window.show_status("Output pinned for this session.")

    def use_bearer(self):
        if self.result.raw_token:
            self.stage()

    def stage(self):
        if self.runner is not None:
            if self.result.request:
                self.runner.import_draft(self.result.request)
            elif self.result.raw_token and self.runner.token(self.result.raw_token):
                self.window.show_status("Session bearer token ready for the Runner.")
            return
        if self.result.raw_token:
            if self.bearer and self.bearer != self.result.raw_token:
                if QMessageBox.question(self.window, "Replace bearer token?",
                                        "Replace the token staged for this session?",
                                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                        QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
                    return
            self.bearer = self.result.raw_token
            message = "Bearer token staged in memory."
        elif self.result.request:
            self.staged_request = self.result.request
            message = "Request staged in memory for the HTTP Runner."
        else:
            return
        self.window.show_status(message)

    def close(self):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.staged_request = None
        self.session_pin = None
        self.bearer = ""
