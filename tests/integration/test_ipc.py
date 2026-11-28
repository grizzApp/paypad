import os
from pathlib import Path
import socket as unix_socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.qt_support import APP, wait_until
from PyQt6.QtNetwork import QLocalSocket

from services.ipc_service import IpcError, IpcService, runtime_directory


def socket_restriction():
    try:
        with unix_socket.socket(unix_socket.AF_UNIX) as probe:
            with tempfile.TemporaryDirectory() as directory:
                probe.bind(str(Path(directory) / "probe.sock"))
    except PermissionError as error:
        return f"Sandbox denies AF_UNIX sockets: {error}"
    return ""


SOCKET_RESTRICTION = socket_restriction()


class IpcTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.instances = []

    def tearDown(self):
        for service in reversed(self.instances):
            service.close()
        self.temp.cleanup()

    def service(self):
        service = IpcService(self.directory)
        self.instances.append(service)
        return service

    @unittest.skipIf(SOCKET_RESTRICTION, SOCKET_RESTRICTION)
    def test_secondary_delivers_and_does_not_remove_primary(self):
        primary = self.service()
        seen = []
        primary.activation_requested.connect(seen.append)
        self.assertTrue(primary.start())
        for command in ("activate", "toggle", "inspector", "runner"):
            secondary = self.service()
            self.assertFalse(secondary.start(command))
            secondary.close()
            wait_until(lambda: len(seen) == ("activate", "toggle", "inspector", "runner").index(command) + 1)
        self.assertEqual(seen, ["activate", "toggle", "inspector", "runner"])

    @unittest.skipIf(SOCKET_RESTRICTION, SOCKET_RESTRICTION)
    def test_invalid_message_never_activates(self):
        primary = self.service()
        primary.start()
        seen = []
        primary.activation_requested.connect(seen.append)
        for payload in (b"quit\n", b"activate\nextra", b"x" * 100):
            socket = QLocalSocket()
            socket.connectToServer(str(self.directory / "instance.sock"))
            self.assertTrue(socket.waitForConnected(500))
            socket.write(payload)
            socket.waitForBytesWritten(500)
            APP.processEvents()
            APP.processEvents()
            socket.abort()
        self.assertEqual(seen, [])

    @unittest.skipIf(SOCKET_RESTRICTION, SOCKET_RESTRICTION)
    def test_stale_socket_and_lock_recovered(self):
        (self.directory / "instance.sock").write_text("stale fixture")
        (self.directory / "instance.lock").write_text(f"99999999\npaypad-fixture\n{unix_socket.gethostname()}\n")
        primary = self.service()
        self.assertTrue(primary.start())
        primary.close()
        self.assertFalse((self.directory / "instance.sock").exists())
        self.assertTrue(self.service().start())

    def test_runtime_private_directory_and_symlink_rejected(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.directory)}):
            directory = runtime_directory()
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            directory.rmdir()
            directory.symlink_to(self.directory, target_is_directory=True)
            with self.assertRaises(IpcError):
                runtime_directory()
            directory.unlink()
            self.directory.chmod(0o755)
            with self.assertRaises(IpcError):
                runtime_directory()

    def test_reject_unknown_startup_command(self):
        with self.assertRaises(IpcError):
            self.service().start("quit")

    @unittest.skipIf(SOCKET_RESTRICTION, SOCKET_RESTRICTION)
    def test_simultaneous_processes_elect_one_primary(self):
        env = {**os.environ, "XDG_RUNTIME_DIR": str(self.directory)}
        processes = []
        try:
            for _ in range(4):
                processes.append(subprocess.Popen(
                    [sys.executable, "-m", "tests.integration.ipc_peer"],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                ))
            outputs = [process.communicate(timeout=8) for process in processes]
            self.assertEqual([p.returncode for p in processes], [0, 0, 0, 0], outputs)
            lines = [line for output, _ in outputs for line in output.splitlines()]
            self.assertEqual(lines.count("primary"), 1, outputs)
            self.assertEqual(lines.count("secondary"), 3, outputs)
            self.assertEqual(lines.count("runner"), 3, outputs)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

    @unittest.skipIf(SOCKET_RESTRICTION, SOCKET_RESTRICTION)
    def test_entrypoint_repeat_launch_and_clean_shutdown(self):
        env = {**os.environ, "XDG_RUNTIME_DIR": str(self.directory), "QT_QPA_PLATFORM": "offscreen"}
        process = subprocess.Popen([sys.executable, "main.py", "--runner"], env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            wait_until(lambda: (self.directory / "paypad/instance.sock").exists())
            result = subprocess.run([sys.executable, "main.py", "--runner"], env=env,
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsNone(process.poll())
            process.terminate()
            _, error = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, error)
            self.assertFalse((self.directory / "paypad/instance.sock").exists())
            self.assertFalse((self.directory / "paypad/instance.lock").exists())
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate()
