from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import re

from PyQt6.QtCore import QObject, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QCompleter,QHBoxLayout,QInputDialog,
    QListWidget,QListWidgetItem,QMessageBox,QPlainTextEdit,QPushButton,QSplitter,QSpinBox)

from core.models import RequestDraft
from data.database import Database, record, safe_body
from services.session_service import export_curl


class HistoryController(QObject):
    delivered = pyqtSignal(object,object,bool)

    def __init__(self, app, path=None):
        super().__init__(app.window)
        self.app=app
        self.window=app.window
        self.view=v=self.window.history
        self.runner=app.runner
        self.db=Database(path or Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"paypad/paypad.db")
        self.settings=QSettings(str(Path(os.environ.get("XDG_CONFIG_HOME",Path.home()/".config"))/"paypad/settings.ini"),QSettings.Format.IniFormat)
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.closed=False
        self.delivered.connect(self.done)
        self.offset=0
        self.generation=0
        self.current={}
        layout=v.layout()
        self.pinned=QCheckBox("Pinned only")
        layout.addWidget(self.pinned)
        split=QSplitter()
        split.setHandleWidth(8)
        split.setChildrenCollapsible(False)
        self.list=QListWidget()
        self.detail=QPlainTextEdit()
        self.detail.setReadOnly(True)
        split.addWidget(self.list)
        split.addWidget(self.detail)
        layout.addWidget(split,1)
        bar=QHBoxLayout()
        self.buttons={}
        for title,callback in (("Restore",self.restore),("Favorite",self.favorite),("Export",self.export),
                               ("Delete",self.delete),("Previous",lambda:self.page(-100)),("Next",lambda:self.page(100))):
            btn=QPushButton(title)
            self.buttons[title]=btn
            btn.setEnabled(False)
            btn.clicked.connect(callback)
            bar.addWidget(btn)
        bar.addStretch()
        layout.addLayout(bar)
        self.delay=QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.refresh)
        v.search.textChanged.connect(self.restart)
        self.pinned.toggled.connect(self.restart)
        self.list.currentItemChanged.connect(self.select)
        self.window.stack.currentChanged.connect(lambda i:self.refresh() if i==2 else None)
        self.runner.history=self
        app.inspector.history=self
        self.window.history_settings=self
        self.run(self.db.open,callback=self.loaded)

    def run(self,fn,*args,callback=None):
        if self.closed: return
        future=self.pool.submit(fn,*args)
        def complete(f):
            try: result=f.result()
            except Exception:
                self.delivered.emit(None,None,False)
            else:
                self.delivered.emit(callback,result,True)
        future.add_done_callback(complete)

    def done(self,callback,result,ok):
        if self.closed: return
        if not ok: self.window.show_status("Local storage unavailable. Check permissions and database version.")
        elif callback: callback(result)

    def loaded(self,_):
        self.run(self.db.retention,self.settings.value("history/days",30,int),self.settings.value("history/max",1000,int))
        self.run(self.db.variables,callback=lambda values:[self.runner.session.values.setdefault(k,v) for k,v in values.items()])
        self.updated()

    def updated(self,_=None):
        self.refresh()
        self.run(self.db.urls,callback=self.complete_urls)

    def complete_urls(self,urls):
        comp=QCompleter(urls,self.runner.view.url)
        self.runner.view.url.setCompleter(comp)

    def restart(self):
        self.offset=0
        self.delay.start(120)

    def page(self,delta):
        if delta>0 and self.list.count()<100: return
        self.offset=max(0,self.offset+delta)
        self.refresh()

    def refresh(self):
        self.generation+=1
        gen=self.generation
        def show(rows):
            if gen!=self.generation: return
            self.list.clear()
            self.detail.clear()
            self.current={}
            for r in rows:
                stamp=datetime.fromtimestamp(r["created_at"]).strftime("%m-%d %H:%M")
                item=QListWidgetItem(f"{'★ ' if r['is_pinned'] else ''}{stamp}  {r['title']}  {r['response_status'] or ''}")
                item.setData(Qt.ItemDataRole.UserRole,(r["kind"],r["id"]))
                self.list.addItem(item)
            self.buttons["Previous"].setEnabled(self.offset>0)
            self.buttons["Next"].setEnabled(len(rows)==100)
            if rows: self.list.setCurrentRow(0)
            else: self.detail.setPlaceholderText("No matches" if self.view.search.text() else "No favorites yet" if self.pinned.isChecked() else "Saved requests and snippets appear here.")
        self.run(self.db.search,self.view.search.text(),self.pinned.isChecked(),self.offset,callback=show)

    def select(self,item,_):
        self.current={}
        for title in ("Restore","Favorite","Export","Delete"): self.buttons[title].setEnabled(False)
        if not item: return
        key=item.data(Qt.ItemDataRole.UserRole)
        def show(row):
            current=self.list.currentItem()
            if current and current.data(Qt.ItemDataRole.UserRole)==key:
                self.current=row
                for title in ("Restore","Export","Delete"): self.buttons[title].setEnabled(bool(row))
                self.buttons["Favorite"].setEnabled("method" in row)
                self.buttons["Favorite"].setText("Unfavorite" if row.get("is_pinned") else "Favorite")
                self.detail.setPlainText(row.get("content") or json.dumps(row,indent=2,ensure_ascii=False))
        self.run(self.db.detail,*key,callback=show)

    def draft(self):
        r=self.current
        return RequestDraft(r["url_template"],r["method"],tuple(map(tuple,json.loads(r["request_headers"] or "[]"))),
                            r["request_body"],None)

    def restore(self):
        if "method" in self.current:
            self.runner.import_draft(self.draft())
        elif self.current:
            inspector=self.window.inspector
            if inspector.dirty and not self.runner.confirm("Replace source?","Replace the current Inspector draft?"): return
            inspector.source.setPlainText(self.current["content"])
            self.window.select_workspace(0)

    def export(self):
        if not self.current: return
        if "method" in self.current:
            try: value=export_curl(self.draft())
            except ValueError: value=json.dumps(self.current,indent=2)
        else: value=self.current["content"]
        self.runner.copy(value)
        self.window.show_status("Saved entry copied. Review redacted values before use.")

    def mutate(self,delete):
        if self.current:
            self.run(self.db.change,"request" if "method" in self.current else "snippet",self.current["id"],delete,callback=self.updated)

    def delete(self):
        if self.current and self.runner.confirm("Delete entry?","Permanently delete this saved entry?"): self.mutate(True)

    def favorite(self):
        self.mutate(False)

    def snapshot(self,draft):
        return draft,self.settings.value("history/mode","Redacted"),tuple(v for k,v in self.runner.session.values.items() if k!="BASE_URL")

    def save(self,snapshot,result):
        draft,mode,secrets=snapshot
        def write():
            self.db.save(record(draft,result,mode,secrets))
        self.run(write,callback=self.updated)

    def pin(self,inspector):
        if not inspector.result.valid or not inspector.view.copy.isEnabled(): return
        text=inspector.view.output.toPlainText()
        for value in self.runner.session.values.values():
            if value: text=text.replace(value,"[redacted]")
        kind=inspector.result.kind
        if kind in ("JSON","Escaped JSON","JWT"):
            text=safe_body(text) or ""
        elif kind=="cURL":
            text=export_curl(inspector.result.request)
        content,ok=QInputDialog.getMultiLineText(self.window,"Pin snippet","Review and remove sensitive data before saving:",text)
        if not ok or not content: return
        if any(v and v in content for v in self.runner.session.values.values()) or re.search(r"eyJ[\w-]*\.[\w-]+\.[\w-]*",content):
            self.window.show_status("Remove session values and raw tokens before saving.")
            return
        if len(content.encode())>262144:
            self.window.show_status("Snippet exceeds 256 KiB.")
            return
        title,ok=QInputDialog.getText(self.window,"Snippet title","Name",text=f"{kind} snippet")
        if ok and title.strip():
            for value in self.runner.session.values.values():
                if value: title=title.replace(value,"[redacted]")
            self.run(self.db.snippet,title.strip()[:100],kind,content,callback=self.updated)

    def variable(self,key,value):
        secret=bool(re.search("KEY|TOKEN|PASS|SECRET|AUTH|COOKIE",key,re.I))
        secret=secret or bool(re.search(r"(?:^Bearer |^Basic |eyJ[\w-]*\.[\w-]+\.)",value,re.I))
        if value and not secret:
            secret=not self.runner.confirm("Save local variable?",f"Store {key} as non-secret plaintext for future sessions?")
        if any(v and v in value for k,v in self.runner.session.values.items() if k!=key):
            secret=True
        self.run(self.db.variable,key,value,bool(secret or not value))

    def preferences(self,layout):
        mode=QComboBox()
        mode.addItems(["Redacted","Metadata only","Private"])
        mode.setCurrentText(self.settings.value("history/mode","Redacted"))
        mode.currentTextChanged.connect(lambda value:self.settings.setValue("history/mode",value))
        layout.addRow("Request history",mode)
        for label,key,maximum in (("Retention (days)","history/days",30),
                                  ("Unpinned records","history/max",1000),
                                  ("Request deadline (seconds)","runner/deadline",30)):
            spin=QSpinBox()
            spin.setRange(1,maximum)
            spin.setValue(self.settings.value(key,maximum,int))
            def changed(value,key=key):
                self.settings.setValue(key,value)
                if key.startswith("history/"):
                    self.run(self.db.retention,self.settings.value("history/days",30,int),
                             self.settings.value("history/max",1000,int),callback=self.updated)
            spin.valueChanged.connect(changed)
            layout.addRow(label,spin)

    def close(self):
        if not self.closed:
            self.closed=True
            self.pool.submit(self.db.close)
            self.pool.shutdown(wait=True)
