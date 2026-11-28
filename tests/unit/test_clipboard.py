import unittest
from unittest.mock import Mock

from services.clipboard_service import ClipboardService


class ClipboardTests(unittest.TestCase):
    def test_active_explicit_read(self):
        provider = Mock(return_value="synthetic text")
        result = ClipboardService(provider).read(active=True, dirty=False)
        self.assertEqual(result.text, "synthetic text")
        provider.assert_called_once()

    def test_hidden_or_dirty_does_not_access_provider(self):
        provider = Mock(return_value="synthetic")
        for active, dirty in ((False, False), (False, True), (True, True)):
            self.assertIsNone(ClipboardService(provider).read(active=active, dirty=dirty).text)
        provider.assert_not_called()

    def test_empty_and_provider_failure_are_safe(self):
        for provider in (lambda: "", Mock(side_effect=RuntimeError("fixture-sensitive-text"))):
            result = ClipboardService(provider).read(active=True, dirty=False)
            self.assertIsNone(result.text)
            self.assertNotIn("fixture-sensitive-text", result.status)

    def test_limit_is_utf8_bytes(self):
        service = ClipboardService(lambda: "a" * ClipboardService.MAX_BYTES)
        self.assertIsNotNone(service.read(active=True, dirty=False).text)
        for text in ("a" * (ClipboardService.MAX_BYTES + 1), "é" * ClipboardService.MAX_BYTES):
            self.assertIsNone(ClipboardService(lambda: text).read(active=True, dirty=False).text)
