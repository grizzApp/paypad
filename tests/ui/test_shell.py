import unittest
from unittest.mock import Mock, patch

from tests.qt_support import APP, FakeTray, wait_until
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtTest import QTest

from controllers.app_controller import AppController
from services.clipboard_service import ClipboardService
from services.tray_service import TrayService
from ui.main_window import MainWindow
from ui.theme import COLORS


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.provider = Mock(return_value="synthetic clipboard fixture")
        self.tray = FakeTray()
        self.controller = AppController(APP, self.window, ClipboardService(self.provider), self.tray)
        self.window.show()
        wait_until(self.window.isActiveWindow)

    def tearDown(self):
        self.window.finish_close()
        APP.removeEventFilter(self.window)
        self.window.deleteLater()
        APP.processEvents()

    def key(self, key, modifiers=Qt.KeyboardModifier.ControlModifier):
        QTest.keyClick(self.window, key, modifiers)
        APP.processEvents()

    def test_dimensions_theme_and_navigation_preserve_draft(self):
        self.assertEqual((self.window.width(), self.window.height()), (860, 520))
        self.assertEqual((self.window.minimumWidth(), self.window.minimumHeight()), (720, 460))
        self.assertTrue(self.window.windowFlags() & Qt.WindowType.FramelessWindowHint)
        for color in COLORS.values():
            if color in (COLORS["background"], COLORS["accent"], COLORS["text"]):
                self.assertIn(color, APP.styleSheet())
        self.window.inspector.source.setPlainText("keep fixture draft")
        self.key(Qt.Key.Key_2)
        self.assertEqual(self.window.stack.currentIndex(), 1)
        self.key(Qt.Key.Key_3)
        self.assertEqual(self.window.stack.currentIndex(), 2)
        self.key(Qt.Key.Key_1)
        self.assertEqual(self.window.inspector.source.toPlainText(), "keep fixture draft")
        self.window.resize(1, 1)
        self.assertEqual((self.window.width(), self.window.height()), (720, 460))

    def test_context_focus_shortcuts(self):
        self.key(Qt.Key.Key_L)
        self.assertTrue(self.window.runner.url.hasFocus())
        self.key(Qt.Key.Key_K)
        self.assertTrue(self.window.history.search.hasFocus())

    def test_standard_editing_remains_available(self):
        editor = self.window.inspector.source
        editor.setFocus()
        QTest.keyClicks(editor, "fixture")
        QTest.keyClick(editor, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.textCursor().selectedText(), "fixture")
        QTest.keyClicks(editor, "replacement")
        QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.toPlainText(), "fixture")

    def test_one_shot_activation_and_dirty_protection(self):
        self.controller.activate("inspector")
        wait_until(lambda: self.provider.call_count == 1)
        self.assertEqual(self.window.inspector.source.toPlainText(), "synthetic clipboard fixture")
        self.controller.activate("inspector")
        self.provider.assert_called_once()
        self.assertIn("protected", self.window.hints.text())
        self.controller.dismiss()
        self.assertFalse(self.window.isVisible())
        self.controller.read_clipboard()
        self.provider.assert_called_once()

    def test_clipboard_shortcut_uses_fixture_once(self):
        self.key(Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.provider.assert_called_once()

    def test_activation_denied_expires_without_read(self):
        self.window.hide()
        self.controller._pending_clipboard = True
        self.controller._activation_expired()
        self.window.show()
        APP.processEvents()
        self.provider.assert_not_called()
        self.assertIn("Focus not granted", self.window.hints.text())

    def test_close_and_escape_hide_with_tray(self):
        self.window.close()
        self.assertFalse(self.window.isVisible())
        self.controller.activate("show")
        self.assertTrue(self.window.isVisible())
        # Offscreen has no compositor to grant activation after a hide/show.
        # Inject focus for shortcut dispatch; actual KDE activation stays manual.
        APP.setActiveWindow(self.window)
        APP.processEvents()
        self.key(Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        self.assertFalse(self.window.isVisible())

    def test_toggle_active_hides_without_reading_clipboard(self):
        self.controller.activate("toggle")
        self.assertFalse(self.window.isVisible())
        self.provider.assert_not_called()

    def test_toggle_visible_background_window_requests_activation(self):
        with patch.object(self.window, "isActiveWindow", return_value=False):
            self.controller.activate("toggle")
            self.assertTrue(self.window.isVisible())
            self.provider.assert_not_called()
        self.controller._activation_expired()

    def test_popup_dismisses_before_window(self):
        self.window.show_preferences()
        wait_until(lambda: self.window._preferences.isVisible())
        self.controller.dismiss()
        self.assertFalse(self.window._preferences.isVisible())
        self.assertTrue(self.window.isVisible())

    def test_no_tray_escape_keeps_visible_close_quits(self):
        self.tray.enabled = False
        self.controller.dismiss()
        self.assertTrue(self.window.isVisible())
        self.assertIn("Tray unavailable", self.window.hints.text())
        self.window.inspector.source.setPlainText("fixture private draft")
        with patch.object(APP, "quit") as quit_app:
            self.window.close()
            quit_app.assert_called_once()
        self.assertTrue(self.tray.closed)
        self.assertFalse(self.window.isVisible())
        self.assertEqual(self.window.inspector.source.toPlainText(), "")

    def test_quit_shortcut_and_idempotent_cleanup(self):
        with patch.object(APP, "quit") as quit_app:
            self.key(Qt.Key.Key_Q)
            self.controller.quit()
            quit_app.assert_called_once()
        self.assertTrue(self.tray.closed)

    def test_future_shortcuts_are_not_registered(self):
        sequences = {s.key().toString(QKeySequence.SequenceFormat.PortableText) for s in self.controller.shortcuts}
        self.assertNotIn("Ctrl+Return", sequences)
        self.assertNotIn("Ctrl+Shift+F", sequences)

    def test_tray_menu_actions_without_desktop_tray(self):
        with patch("services.tray_service.QSystemTrayIcon.isSystemTrayAvailable", return_value=False):
            tray = TrayService(self.window.windowIcon())
            actions = [a for a in tray.menu.actions() if not a.isSeparator()]
            self.assertEqual([a.text() for a in actions], ["Show", "Inspector", "Runner", "Preferences", "Clear Session Token", "Quit"])
            seen = []
            tray.action_requested.connect(seen.append)
            actions[2].trigger()
            self.assertEqual(seen, ["runner"])
            self.assertFalse(tray.available())
            tray.close()
