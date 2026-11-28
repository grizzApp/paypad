import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tests.qt_support import APP,FakeTray,wait_until
from controllers.app_controller import AppController
from controllers.history_controller import HistoryController
from services.clipboard_service import ClipboardService
from services.http_worker import HttpWorker
from services.http_service import HttpService
from ui.main_window import MainWindow
try:
    import httpx
except ImportError:
    httpx=None


@unittest.skipUnless(httpx,"requires HTTPX")
class HistoryUiTest(unittest.TestCase):
    def test_completed_request_persist_search_restore(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{"XDG_CONFIG_HOME":temp}):
            w=MainWindow()
            c=AppController(APP,w,ClipboardService(lambda:""),FakeTray())
            history=HistoryController(c,Path(temp)/"data/test.db")
            try:
                c.runner.worker_factory=lambda:HttpWorker(lambda:HttpService(httpx.MockTransport(
                    lambda req:httpx.Response(201,json={"token":"synthetic-only"}))))
                w.runner.url.setText("http://localhost/fixture")
                c.runner.toggle()
                wait_until(lambda:history.current.get("response_status")==201)
                self.assertNotIn("synthetic-only",str(history.current))
                w.runner.load(c.runner.view.draft())
                w.runner.url.clear()
                history.restore()
                self.assertEqual(w.runner.url.text(),"http://localhost/fixture")
                history.favorite()
                wait_until(lambda:history.current.get("is_pinned")==1)
                self.assertIsNotNone(w.runner.url.completer())
            finally:
                c.runner.close()
                history.close()
                w.finish_close()
                c.inspector.close()
                APP.removeEventFilter(w)
                w.deleteLater()
                APP.processEvents()
