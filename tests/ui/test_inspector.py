import unittest

from tests.qt_support import APP, wait_until
from controllers.inspector_controller import InspectorController
from ui.main_window import MainWindow
from tests.unit.test_inspector import token


class InspectorUiTests(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        self.copied = []
        self.controller = InspectorController(self.window, self.copied.append)
        self.view = self.window.inspector

    def tearDown(self):
        self.window.finish_close()
        self.controller.close()
        self.window.deleteLater()
        APP.processEvents()

    def test_transform_copy_and_stale_results(self):
        self.view.source.setPlainText('["' + 'z' * 100000 + '"]')
        self.controller.poll()
        self.view.source.setPlainText('{"key": 10}')
        wait_until(lambda: self.controller.result.kind == "JSON")
        self.view.mode.setCurrentText("Minify")
        wait_until(lambda: self.view.output.toPlainText() == '{"key":10}')
        self.view.copy.click()
        self.assertEqual(self.copied, ['{"key":10}'])
        self.assertEqual(self.view.source.toPlainText(), '{"key": 10}')
        self.assertIsNotNone(self.controller.highlight.document())

    def test_context_actions_are_explicit(self):
        raw = token({}, {"exp": 1})
        self.view.source.setPlainText(raw)
        wait_until(lambda: self.controller.result.kind == "JWT")
        self.assertEqual(self.controller.bearer, "")
        self.view.action.click()
        self.assertEqual(self.controller.bearer, raw)
        self.view.mode.setCurrentText("Raw")
        wait_until(lambda: self.view.output.toPlainText() == raw)
        self.view.source.setPlainText("curl https://example.test")
        wait_until(lambda: self.controller.result.kind == "cURL")
        self.assertIsNone(self.controller.staged_request)
        self.view.action.click()
        self.assertEqual(self.controller.staged_request.url, "https://example.test")
