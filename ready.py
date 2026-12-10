"""Local readiness endpoint backed by a status file."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def is_ready(status_file):
    try:
        return status_file.read_text(encoding="utf-8").strip() == "ready"
    except (OSError, UnicodeError):
        return False


def make_handler(status_file):
    class ReadyHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/ready":
                self.send_error(404)
                return
            ready = is_ready(status_file)
            body = b'{"ready":true}' if ready else b'{"ready":false}'
            self.send_response(200 if ready else 503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ReadyHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status-file", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", args.port), make_handler(args.status_file)) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
