import asyncio
import unittest
from core.models import RequestDraft
from controllers.request_controller import RequestController
from services.http_service import Response
from services.http_worker import HttpWorker
from tests.qt_support import APP, wait_until
from ui.main_window import MainWindow


class FixtureService:
    async def execute(self,draft):
        await asyncio.sleep(1 if draft.url.endswith("/slow") else .02)
        return Response("Completed",status=201,elapsed_ms=20,observed=12,body="fixture",token="synthetic")

    async def close(self):
        pass


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        self.copied = []
        self.controller = RequestController(self.window,self.copied.append,lambda: HttpWorker(FixtureService))
        self.view = self.window.runner

    def tearDown(self):
        self.controller.close()
        self.window.finish_close()

    def test_submit_adopt_export(self):
        self.controller.import_draft(RequestDraft("https://example.test","POST",(("X-Test","fixture"),),"body",None))
        self.view.send.click()
        wait_until(lambda:not self.controller.busy)
        self.assertIn("201",self.view.status.text())
        self.assertNotIn("TOKEN",self.controller.session.values)
        self.view.adopt.click()
        self.assertEqual(self.controller.session.values["TOKEN"],"synthetic")
        self.controller.export()
        self.assertNotIn("synthetic",self.copied[0])

    def test_cancel_and_retry(self):
        self.view.url.setText("https://example.test/slow")
        self.controller.toggle()
        wait_until(lambda:self.controller.pending is None)
        self.controller.cancel()
        wait_until(lambda:not self.controller.busy)
        self.assertIn("Cancelled",self.view.status.text())
        self.view.url.setText("https://example.test")
        self.controller.toggle()
        wait_until(lambda:not self.controller.busy)
        self.assertIn("201",self.view.status.text())
