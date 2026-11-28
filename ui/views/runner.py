from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QHBoxLayout,QHeaderView,QLabel,
    QLineEdit,QPlainTextEdit,QPushButton,QSplitter,QTabWidget,QTableWidget,
    QTableWidgetItem,QVBoxLayout,QWidget)

from core.models import RequestDraft
from services.session_service import METHODS
from ui.theme import code_font


def combo(items):
    control = QComboBox()
    control.addItems(items)
    return control


def page():
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(4,4,4,4)
    return widget,layout


class RunnerView(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        bar = QHBoxLayout()
        self.method = combo(METHODS)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https:// or {{BASE_URL}}")
        self.url.setAccessibleName("Request URL")
        self.send = QPushButton("Send")
        self.send.setObjectName("send")
        self.variables = QPushButton("Session")
        for control in (self.method,self.url,self.send,self.variables):
            bar.addWidget(control,1 if control is self.url else 0)
        layout.addLayout(bar)
        split = QSplitter()
        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        body, column = page()
        self.body_type = combo(["None","JSON","Raw"])
        self.body = QPlainTextEdit()
        self.body.setFont(code_font())
        self.body.setPlaceholderText("Request body")
        column.addWidget(self.body_type)
        column.addWidget(self.body)
        self.body_type.currentTextChanged.connect(lambda kind:self.body.setEnabled(kind!="None"))
        self.body.setEnabled(False)
        self.tabs.addTab(body,"Body")
        headers,column = page()
        self.headers = QTableWidget(0,3)
        self.headers.setHorizontalHeaderLabels(["Use","Name","Value"])
        self.headers.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.headers.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        column.addWidget(self.headers)
        row = QHBoxLayout()
        for label,callback in (("Add",lambda:self.add_header()),("Remove",lambda:self.headers.removeRow(self.headers.currentRow()))):
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        row.addStretch()
        column.addLayout(row)
        self.tabs.addTab(headers,"Headers")
        auth,column = page()
        self.auth = combo(["None","Bearer","Basic"])
        self.user = QLineEdit()
        self.user.setPlaceholderText("Username")
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        for widget in (self.auth,self.user,self.secret):
            column.addWidget(widget)
        column.addStretch()
        self.tabs.addTab(auth,"Auth")
        self.auth.currentTextChanged.connect(self.auth_changed)
        self.auth_changed("None")
        right,column = page()
        self.response_tabs = QTabWidget()
        self.preview = QPlainTextEdit()
        self.preview.setPlaceholderText("Send a request to see the response.")
        self.response_headers = QPlainTextEdit()
        self.response_headers.setPlaceholderText("Response headers appear here.")
        for title,editor in (("Body",self.preview),("Headers",self.response_headers)):
            editor.setReadOnly(True)
            editor.setFont(code_font())
            self.response_tabs.addTab(editor,title)
        column.addWidget(self.response_tabs)
        row = QHBoxLayout()
        self.copy = QPushButton("Copy")
        self.copy.setEnabled(False)
        self.adopt = QPushButton("Use token")
        self.adopt.hide()
        row.addWidget(self.copy)
        row.addWidget(self.adopt)
        row.addStretch()
        column.addLayout(row)
        split.addWidget(right)
        split.setChildrenCollapsible(False)
        split.setSizes([400,400])
        layout.addWidget(split,1)
        row = QHBoxLayout()
        self.follow = QCheckBox("Follow redirects")
        self.export = QPushButton("Export cURL")
        row.addWidget(self.follow)
        row.addWidget(self.export)
        row.addStretch()
        layout.addLayout(row)
        self.status = QLabel("Idle")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def auth_changed(self, kind):
        self.user.setVisible(kind=="Basic")
        self.secret.setVisible(kind!="None")
        self.secret.setPlaceholderText("Token or {{TOKEN}}" if kind=="Bearer" else "Password")

    def add_header(self,name="",value=""):
        row = self.headers.rowCount()
        self.headers.insertRow(row)
        enabled = QTableWidgetItem()
        enabled.setCheckState(Qt.CheckState.Checked)
        for i,item in enumerate((enabled,QTableWidgetItem(name),QTableWidgetItem(value))):
            self.headers.setItem(row,i,item)

    def draft(self):
        headers = [(self.headers.item(i,1).text(),self.headers.item(i,2).text())
                   for i in range(self.headers.rowCount()) if self.headers.item(i,0).checkState()==Qt.CheckState.Checked]
        auth = self.auth.currentText()
        if auth=="Bearer":
            if any(k.lower()=="authorization" for k,_ in headers):
                raise ValueError("Choose one authorization source.")
            headers.append(("Authorization","Bearer "+(self.secret.text() or "{{TOKEN}}")))
        return RequestDraft(self.url.text().strip(),self.method.currentText(),tuple(headers),
            None if self.body_type.currentText()=="None" else self.body.toPlainText(),
            (self.user.text(),self.secret.text()) if auth=="Basic" else None,self.follow.isChecked())

    def load(self,draft):
        self.url.setText(draft.url)
        self.method.setCurrentText(draft.method)
        self.headers.setRowCount(0)
        for key,value in draft.headers:
            self.add_header(key,value)
        self.body.setPlainText(draft.body or "")
        self.body_type.setCurrentText("Raw" if draft.body is not None else "None")
        self.follow.setChecked(draft.follow_redirects)
        self.auth.setCurrentText("Basic" if draft.basic_auth else "None")
        user,password = draft.basic_auth or ("","")
        self.user.setText(user)
        self.secret.setText(password)
