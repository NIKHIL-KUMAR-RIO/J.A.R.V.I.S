"""
dashboard/telemetry_server.py — Lightweight HTTP Telemetry & Cost Dashboard Server.

Runs a pure-Python, zero-dependency HTTP server on port 8088 serving the
cyberpunk JARVIS Telemetry & Cost Monitor.

Endpoints:
  GET  /           -> Serves dashboard/static/telemetry.html
  GET  /api/stats  -> Returns live JSON telemetry summary
  POST /api/reset  -> Clears in-memory session call buffer

Safe to run in background daemon thread.
"""

from __future__ import annotations

import json
import os
import socket
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from core import telemetry

_BASE_DIR = Path(__file__).resolve().parent.parent
_STATIC_FILE = _BASE_DIR / "dashboard" / "static" / "telemetry.html"

_SERVER_INSTANCE: Optional[HTTPServer] = None
_SERVER_THREAD: Optional[threading.Thread] = None
_SERVER_PORT: int = 8088
_SERVER_LOCK = threading.RLock()
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


class TelemetryHandler(BaseHTTPRequestHandler):
    """HTTP request handler for telemetry dashboard."""

    def log_message(self, format, *args):
        # Silence default stderr spam to keep JARVIS console pristine
        pass

    def _is_trusted_local_request(self) -> bool:
        """Verify Host and optional Origin/Referer belong to loopback (blocks DNS rebinding/CSRF)."""
        host = (self.headers.get("Host") or "").split(":", 1)[0].strip().lower()
        if host and host not in _LOCAL_HOSTS:
            return False
        for hdr in ("Origin", "Referer"):
            val = self.headers.get(hdr)
            if val:
                parsed = urlparse(val)
                h = (parsed.hostname or "").lower()
                if h not in _LOCAL_HOSTS:
                    return False
        return True

    def do_GET(self):
        if not self._is_trusted_local_request():
            self.send_error(403, "Forbidden")
            return
        url_path = self.path.split("?")[0]

        if url_path in ("/", "/index.html", "/telemetry"):
            if not _STATIC_FILE.exists():
                self.send_error(404, "telemetry.html not found")
                return
            content = _STATIC_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(content)

        elif url_path == "/api/stats":
            summary = telemetry.get_summary()
            payload = json.dumps(summary).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(payload)

        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        if not self._is_trusted_local_request():
            self.send_error(403, "Forbidden")
            return
        url_path = self.path.split("?")[0]
        if url_path == "/api/reset":
            telemetry.reset_session()
            payload = json.dumps({"status": "ok"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_error(404, "Not Found")


def _is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(port: int = 8088) -> str:
    """Start the telemetry dashboard HTTP server in a background daemon thread."""
    global _SERVER_INSTANCE, _SERVER_THREAD, _SERVER_PORT

    with _SERVER_LOCK:
        if _SERVER_INSTANCE is not None and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return f"http://localhost:{_SERVER_PORT}"

        chosen_port = port
        if _is_port_in_use(chosen_port):
            # Try 8089 if 8088 is occupied
            chosen_port = port + 1

        try:
            # Loopback-only binding prevents unauthenticated LAN access
            _SERVER_INSTANCE = HTTPServer(("127.0.0.1", chosen_port), TelemetryHandler)
            _SERVER_PORT = chosen_port

            def _serve():
                try:
                    _SERVER_INSTANCE.serve_forever()
                except Exception:
                    pass

            _SERVER_THREAD = threading.Thread(target=_serve, daemon=True, name="telemetry-http")
            _SERVER_THREAD.start()
            print(f"[TelemetryServer] 🌐 Dashboard live at http://localhost:{_SERVER_PORT}")
            return f"http://localhost:{_SERVER_PORT}"
        except Exception as e:
            print(f"[TelemetryServer] ❌ Failed to bind HTTP server on port {chosen_port}: {e}")
            return f"http://localhost:{port}"


def get_server_url() -> Optional[str]:
    with _SERVER_LOCK:
        if _SERVER_INSTANCE is not None and _SERVER_THREAD is not None and _SERVER_THREAD.is_alive():
            return f"http://localhost:{_SERVER_PORT}"
        return None


def is_running() -> bool:
    with _SERVER_LOCK:
        return _SERVER_THREAD is not None and _SERVER_THREAD.is_alive()


def stop_server() -> None:
    global _SERVER_INSTANCE, _SERVER_THREAD
    with _SERVER_LOCK:
        if _SERVER_INSTANCE is not None:
            try:
                _SERVER_INSTANCE.shutdown()
                _SERVER_INSTANCE.server_close()
            except Exception:
                pass
            _SERVER_INSTANCE = None
            _SERVER_THREAD = None
