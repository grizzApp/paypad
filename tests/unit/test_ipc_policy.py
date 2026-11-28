"""Coordination policy tests with synthetic socket adapters, not IPC evidence."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tests.qt_support import APP
from services.ipc_service import IpcError, IpcService


class IpcPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = IpcService(Path(self.temp.name))
        self.service._lock = Mock()
        self.service._server = Mock()

    def tearDown(self):
        self.service.close()
        self.temp.cleanup()

    def test_primary_owns_lock_before_removing_stale_endpoint(self):
        events = []
        self.service._lock.tryLock.side_effect = lambda timeout: events.append("lock") or True
        self.service._server.listen.side_effect = lambda path: events.append("listen") or True
        with patch("services.ipc_service.QLocalServer.removeServer", side_effect=lambda path: events.append("remove")):
            self.assertTrue(self.service.start())
            self.assertEqual(events, ["lock", "remove", "listen"])
            self.service.close()
            self.service.close()
        self.service._lock.unlock.assert_called_once()

    def test_listen_failure_releases_lock(self):
        self.service._lock.tryLock.return_value = True
        self.service._server.listen.return_value = False
        with patch("services.ipc_service.QLocalServer.removeServer"):
            with self.assertRaises(IpcError):
                self.service.start()
        self.service._lock.unlock.assert_called_once()

    def test_secondary_sends_minimal_activation_without_removing_socket(self):
        self.service._lock.tryLock.return_value = False
        with patch("services.ipc_service.QLocalSocket") as socket_type, patch("services.ipc_service.QLocalServer.removeServer") as remove:
            socket_type.return_value.waitForConnected.return_value = True
            socket_type.return_value.waitForBytesWritten.return_value = True
            self.assertFalse(self.service.start("toggle"))
            socket_type.return_value.write.assert_called_once_with(b"toggle\n")
            remove.assert_not_called()
            self.service._lock.unlock.assert_not_called()

    def test_failed_secondary_delivery_reports_failure(self):
        self.service._lock.tryLock.return_value = False
        with patch("services.ipc_service.QLocalSocket") as socket_type:
            socket_type.return_value.waitForConnected.return_value = True
            socket_type.return_value.waitForBytesWritten.return_value = False
            with self.assertRaises(IpcError):
                self.service.start()
            socket_type.return_value.abort.assert_called_once()

    def test_unavailable_primary_has_bounded_wait(self):
        self.service._lock.tryLock.return_value = False
        with patch("services.ipc_service.QLocalSocket") as socket_type, patch("services.ipc_service.time.monotonic", side_effect=[0, 3]):
            socket_type.return_value.waitForConnected.return_value = False
            with self.assertRaises(IpcError):
                self.service.start()

    def test_protocol_rejects_invalid_or_oversized_messages(self):
        seen = []
        self.service.activation_requested.connect(seen.append)
        for payload in (b"activate\n", b"quit\n", b"activate\nextra", b"x" * 65):
            client = Mock()
            client.bytesAvailable.return_value = len(payload)
            client.canReadLine.return_value = True
            client.readAll.return_value = payload
            self.service._read(client)
        self.assertEqual(seen, ["activate"])

    def test_fragmented_message_waits_for_newline(self):
        seen = []
        self.service.activation_requested.connect(seen.append)
        client = Mock()
        client.bytesAvailable.return_value = 3
        client.canReadLine.return_value = False
        self.service._read(client)
        self.assertEqual(seen, [])
        client.readAll.assert_not_called()
        client.bytesAvailable.return_value = 7
        client.canReadLine.return_value = True
        client.readAll.return_value = b"runner\n"
        self.service._read(client)
        self.assertEqual(seen, ["runner"])
