import re
from PyQt6.QtCore import QObject
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMessageBox
from ui.theme import COLORS
from core.models import RequestDraft
from services.http_service import Response
from services.http_worker import HttpWorker
from services.session_service import Session, export_curl
from ui.widgets.json_highlighter import JsonHighlighter


class RequestController(QObject):
    def __init__(self, window, copy, worker_factory=HttpWorker):
        super().__init__(window)
        self.window = window
        self.view = v = window.runner
        self.copy = copy
        self.session = Session()
        self.worker_factory = worker_factory
        self.worker_ready = False
        self.worker = None
        self.pending = None
        self.serial = 0
        self.busy = False
        self.closing = False
        self.response_token = ""
        self.response_origin = None
        self.highlight = JsonHighlighter(None)
        v.send.clicked.connect(self.toggle)
        v.export.clicked.connect(self.export)
        v.variables.clicked.connect(self.edit_variable)
        v.copy.clicked.connect(self.copy_response)
        v.adopt.clicked.connect(self.adopt)
        for key,callback in (("Ctrl+Return",self.toggle),("Ctrl+Enter",self.toggle),
                             ("Ctrl+Shift+X",self.cancel),("Ctrl+Shift+E",self.export),("Ctrl+N",self.new)):
            shortcut = QShortcut(QKeySequence(key),window)
            shortcut.activated.connect(lambda callback=callback: callback() if window.stack.currentWidget() is v else None)

    def confirm(self,title,message):
        return QMessageBox.question(self.window,title,message,QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Yes

    def new(self):
        self.import_draft(RequestDraft("","GET",(),None,None))

    def import_draft(self,draft):
        if self.busy:
            self.window.show_status("Finish or cancel the active request first.")
            return False
        v = self.view
        if (v.url.text() or v.body.toPlainText() or v.headers.rowCount() or v.auth.currentText()!="None") and not self.confirm("Replace request?","Replace the current request draft?"):
            return False
        v.load(draft)
        self.clear_response()
        v.status.setText("Idle")
        self.window.select_workspace(1)
        return True

    def clear_response(self):
        self.response_token = ""
        self.view.adopt.hide()
        self.view.copy.setEnabled(False)
        self.highlight.setDocument(None)
        self.view.preview.clear()
        self.view.response_headers.clear()

    def token(self,value,source=None):
        old = self.session.values.get("TOKEN")
        if old and old!=value and not self.confirm("Replace bearer token?","Replace the current session token?"):
            return False
        self.session.values["TOKEN"] = value
        if source:
            self.session.scopes.setdefault(self.session.fingerprint(value),set()).add(source)
        self.view.auth.setCurrentText("Bearer")
        self.view.secret.setText("{{TOKEN}}")
        return True

    def adopt(self):
        if self.response_token and self.token(self.response_token,self.response_origin):
            self.view.adopt.hide()
            self.window.show_status("Response token saved for this session.")

    def edit_variable(self):
        names = sorted({"BASE_URL","TOKEN","API_KEY",*self.session.values})
        name,ok = QInputDialog.getItem(self.window,"Session variable","Name",names,0,True)
        if not ok:
            return
        if not re.fullmatch("[A-Za-z_][A-Za-z_0-9]*",name):
            self.window.show_status("Invalid variable name.")
            return
        value,ok = QInputDialog.getText(self.window,"Session variable","Value (empty clears)",QLineEdit.EchoMode.Password)
        if ok:
            if value and name=="TOKEN":
                if not self.token(value): return
            elif value:
                self.session.values[name] = value
            else:
                self.session.values.pop(name,None)
            if hasattr(self,"history"):
                self.history.variable(name,value)

    def export(self):
        try:
            value = export_curl(self.view.draft())
        except ValueError as exc:
            self.view.status.setText(str(exc))
            return
        self.copy(value)
        self.window.show_status("Redacted cURL copied. Fill in templates and redacted values before use.")

    def copy_response(self):
        self.copy(self.view.response_tabs.currentWidget().toPlainText())

    def toggle(self):
        if self.busy:
            self.cancel()
            return
        v = self.view
        v.status.setStyleSheet("")
        v.status.setText("Validating")
        try:
            prepared = self.session.prepare(v.draft(),v.body_type.currentText())
        except ValueError as exc:
            v.status.setText("Failed · " + str(exc))
            return
        if self.session.needs_confirmation(prepared) and not self.confirm("Reuse credentials?",
                f"Allow reuse of request values at {prepared.destination[0]}://{prepared.destination[1]}:{prepared.destination[2]}?"):
            v.status.setText("Cancelled")
            return
        self.clear_response()
        if hasattr(self,"history"):
            self.history_snapshot=self.history.snapshot(v.draft())
        self.pending = prepared
        self.serial += 1
        self.busy = True
        v.send.setText("Cancel")
        v.status.setText("Sending")
        if self.worker is None:
            self.worker = self.worker_factory()
            self.worker.ready.connect(self.dispatch)
            self.worker.unavailable.connect(self.unavailable)
            self.worker.finished_request.connect(self.finish)
            self.worker.start()
        elif self.worker_ready:
            self.dispatch()

    def dispatch(self):
        self.worker_ready = True
        if self.pending and not self.closing:
            self.session.remember(self.pending)
            self.response_origin = self.pending.destination
            deadline=self.history.settings.value("runner/deadline",30,int) if hasattr(self,"history") else 30
            self.worker.submit(self.serial,self.pending.draft,max(1,min(30,deadline)))
            self.pending = None

    def archive(self,result):
        if getattr(self,"history_snapshot",None):
            self.history.save(self.history_snapshot,result)
            self.history_snapshot=None

    def idle_controls(self):
        self.busy = False
        self.pending = None
        self.view.send.setEnabled(True)
        self.view.send.setText("Send")

    def unavailable(self):
        if self.closing:
            return
        self.archive(Response("Failed"))
        self.worker_ready = False
        self.worker.wait()
        self.worker = None
        self.idle_controls()
        self.view.status.setText("Failed · HTTPX transport unavailable. Check project dependencies.")

    def cancel(self):
        if not self.busy:
            return
        if self.pending:
            self.archive(Response("Cancelled"))
            self.idle_controls()
            self.view.status.setText("Cancelled")
        else:
            self.view.send.setEnabled(False)
            self.worker.cancel()

    def finish(self,serial,result):
        if serial!=self.serial or self.closing or not self.busy:
            return
        self.archive(result)
        self.idle_controls()
        v = self.view
        if result.state!="Completed":
            v.status.setText(" · ".join(filter(None,(result.state,result.message))))
            return
        v.preview.setPlainText(result.body)
        v.response_headers.setPlainText(result.headers)
        if result.json_body and len(result.body)<64000:
            self.highlight.setDocument(v.preview.document())
        v.status.setText(f"HTTP {result.status} · {result.elapsed_ms} ms · {result.observed} bytes observed" +
                         (" · Preview truncated" if result.truncated else ""))
        color = {2:"success",3:"accent",4:"warning",5:"error"}.get(result.status // 100,"text")
        v.status.setStyleSheet(f"color: {COLORS[color]}")
        self.response_token = result.token
        v.adopt.setVisible(bool(result.token))
        v.copy.setEnabled(True)

    def close(self):
        if self.busy: self.archive(Response("Cancelled"))
        self.closing = True
        self.pending = None
        if self.worker:
            self.worker.close()
        self.response_token = ""
        self.session.clear()
        self.view.load(RequestDraft("","GET",(),None,None))
        self.clear_response()
