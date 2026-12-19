"""Lightweight authenticated Windows Desktop Automation bridge for JARVIS AI.

Listens on 127.0.0.1:8765 and enforces the shared X-Jarvis-Desktop-Token header.
Uses strict allowlisted actions only — zero arbitrary shell execution.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.services.desktop_bridge import execute_local_desktop_action  # noqa: E402

SETTINGS = get_settings()
EXPECTED_TOKEN = SETTINGS.jarvis_desktop_token


class BridgeHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authorized(self) -> bool:
        return self.headers.get("X-Jarvis-Desktop-Token", "") == EXPECTED_TOKEN

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            if not self._authorized():
                return self._send(401, {"detail": "Invalid desktop bridge token"})
            return self._send(200, {"ok": True, "service": "jarvis-windows-bridge"})
        return self._send(404, {"detail": "Not found"})

    def do_POST(self):  # noqa: N802
        if not self._authorized():
            return self._send(401, {"detail": "Invalid desktop bridge token"})
        if self.path != "/action":
            return self._send(404, {"detail": "Not found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        result = execute_local_desktop_action(body.get("action", ""), body.get("params", {}))
        return self._send(200 if result.get("ok") else 400, result)

    def log_message(self, format, *args):  # noqa: A002
        return


def main():
    port = 8765
    server = HTTPServer(("127.0.0.1", port), BridgeHandler)
    print(f"JARVIS Windows Desktop Bridge listening on http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
