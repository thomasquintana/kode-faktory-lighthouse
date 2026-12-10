"""Loopback HTTP tests for the file-backed readiness endpoint."""

import errno
import http.client
import json
from http.server import HTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from ready import make_handler


# Announce the kernel-assigned port without changing application argument
# handling, the serving loop, or any HTTP responses.
CLI_WITH_PORT_FILE = """
import http.server
from pathlib import Path
import runpy
import sys

script, port_file = sys.argv[1:3]
sys.argv[:] = [script, *sys.argv[3:]]

class ReportingServer(http.server.HTTPServer):
    def server_activate(self):
        super().server_activate()
        port = Path(port_file)
        temporary = port.with_suffix('.tmp')
        temporary.write_text(str(self.server_port), encoding='ascii')
        temporary.replace(port)

http.server.HTTPServer = ReportingServer
runpy.run_path(script, run_name='__main__')
"""


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.status_file = Path(directory) / "status"

    def assert_readiness(self, expected_status, expected_ready):
        with HTTPServer(("127.0.0.1", 0), make_handler(self.status_file)) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                self.assert_endpoint(server.server_port, expected_status, expected_ready)
            finally:
                server.shutdown()
                worker.join()

    def assert_endpoint(self, port, expected_status, expected_ready):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/ready")
            with conn.getresponse() as response:
                self.assertEqual(response.status, expected_status)
                body = json.loads(response.read())
                self.assertEqual(body, {"ready": expected_ready})
                self.assertIs(body["ready"], expected_ready)
        finally:
            conn.close()

    def test_exact_token(self):
        self.status_file.write_bytes(b"ready")
        self.assert_readiness(200, True)

    def test_trailing_newline(self):
        self.status_file.write_bytes(b"ready\n")
        self.assert_readiness(200, True)

    def test_surrounding_whitespace(self):
        self.status_file.write_bytes(b"\tready \n")
        self.assert_readiness(200, True)

    def test_wrong_case(self):
        self.status_file.write_bytes(b"READY")
        self.assert_readiness(503, False)

    def test_wrong_token(self):
        self.status_file.write_bytes(b"not ready")
        self.assert_readiness(503, False)

    def test_missing_file(self):
        self.assertFalse(self.status_file.exists())
        self.assert_readiness(503, False)

    def test_unreadable_file(self):
        self.status_file.write_bytes(b"ready")
        denial = PermissionError(errno.EACCES, "Permission denied", str(self.status_file))
        with patch.object(Path, "read_text", autospec=True, side_effect=denial) as read:
            self.assert_readiness(503, False)
            read.assert_called_once_with(self.status_file, encoding="utf-8")

    def test_cli_reads_the_selected_status_file(self):
        script = Path(__file__).resolve().with_name("ready.py")
        port_file = self.status_file.with_name("port")
        selected = self.status_file.with_name("selected-status")
        # Leave a different ready file in place throughout the test.
        self.status_file.write_bytes(b"ready")
        with subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", CLI_WITH_PORT_FILE, str(script),
             str(port_file), "--status-file", str(selected), "--port", "0"],
            stderr=subprocess.PIPE, text=True,
        ) as child:
            try:
                deadline = time.monotonic() + 5
                while not port_file.is_file():
                    if child.poll() is not None:
                        self.fail(f"Lighthouse CLI exited during startup: {child.stderr.read(512)}")
                    if time.monotonic() >= deadline:
                        self.fail("Lighthouse CLI did not publish its loopback port")
                    time.sleep(0.02)
                port = int(port_file.read_text(encoding="ascii"))

                self.assert_endpoint(port, 503, False)
                selected.write_bytes(b"ready\n")
                self.assert_endpoint(port, 200, True)
                selected.unlink()
                self.assert_endpoint(port, 503, False)
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
