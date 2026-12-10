"""Loopback HTTP tests for the file-backed readiness endpoint."""

import errno
import http.client
import json
from http.server import HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from ready import make_handler


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.status_file = Path(directory) / "status"

    def assert_readiness(self, expected_status, expected_ready):
        with HTTPServer(("127.0.0.1", 0), make_handler(self.status_file)) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    conn.request("GET", "/ready")
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, expected_status)
                        body = json.loads(response.read())
                        self.assertEqual(body, {"ready": expected_ready})
                        self.assertIs(body["ready"], expected_ready)
                finally:
                    conn.close()
            finally:
                server.shutdown()
                worker.join()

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


if __name__ == "__main__":
    unittest.main()
