"""Photos of working, straight from the phone.

A second, separate little web server that other devices can reach. It serves one
page and accepts one thing, a JPEG with the pairing key, and knows nothing about
the tutors, the notes or `/api`: Study Desk itself stays on 127.0.0.1. It listens
only while a phone is paired. Standard library only.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
MAX_BYTES = 20 * 1024 * 1024
MAX_WAITING = 30
MAX_CONNECTIONS = 20
PHOTO_SECONDS = 60      # one photo must arrive within this
HEADERS = {
    "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}
TAILNET = ipaddress.ip_network("100.64.0.0/10")
UNPAIRED_PAGE = (b"<!doctype html><meta name=viewport content='width=device-width'>"
                 b"<p>This link is no longer paired. Scan the code in Study Desk again.")


class Handler(BaseHTTPRequestHandler):
    server_version = "StudyDeskPhone"
    sys_version = ""
    timeout = 20

    def log_message(self, fmt, *args):      # never: the page's address carries the key
        pass

    def reply(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def say(self, status: int, message: str = "") -> None:
        self.reply(status, json.dumps({"error": message} if message else {"ok": True}).encode("utf-8"),
                   "application/json")

    def refuse(self, status: int, message: str) -> None:
        """Answer without keeping the body. A little of it is read and dropped, since
        closing with unread data can lose the reply."""
        self.say(status, message)
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.5)
            end, left = time.time() + 2, MAX_BYTES
            while left > 0 and time.time() < end:
                got = self.connection.recv(65536)
                if not got:
                    break
                left -= len(got)
        except OSError:
            pass

    def do_GET(self) -> None:
        phone = self.server.phone
        if self.path == "/icon.png":
            self.reply(200, (STATIC / "icon-192.png").read_bytes(), "image/png")
        elif self.path.startswith("/p/"):
            if phone.good(self.path[3:]):
                self.reply(200, (STATIC / "phone.html").read_bytes(), "text/html; charset=utf-8")
            else:
                self.reply(404, UNPAIRED_PAGE, "text/html; charset=utf-8")
        else:
            self.say(404, "not found")

    def do_POST(self) -> None:
        phone = self.server.phone
        if self.path != "/photo":
            return self.refuse(404, "not found")
        if not phone.good(self.headers.get("X-Phone-Key", "")):     # before any of the body is read
            return self.refuse(403, "Not paired. Scan the code in Study Desk again.")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if length < 0:
            return self.refuse(411, "Content-Length is required.")
        if length > MAX_BYTES:
            return self.refuse(413, "Over 20 MB.")
        if phone.full():
            return self.refuse(429, f"{MAX_WAITING} photos are waiting. Open a chat in Study Desk first.")
        body, end = bytearray(), time.time() + PHOTO_SECONDS
        while len(body) < length:
            got = self.rfile.read1(min(65536, length - len(body)))
            if not got or time.time() > end:
                return
            body += got
        if not body.startswith(b"\xff\xd8\xff"):
            return self.say(415, "Not a photo.")
        if phone.add(bytes(body)):
            self.say(200)
        else:
            self.say(429, f"{MAX_WAITING} photos are waiting. Open a chat in Study Desk first.")


class Listener(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(self, phone: "Phone") -> None:
        self.phone = phone
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(("0.0.0.0", phone.port), Handler)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.socket.bind(self.server_address)       # without HTTPServer's slow reverse look-up
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = "study-desk", self.server_address[1]

    def process_request(self, request, client_address) -> None:
        if not self.slots.acquire(blocking=False):      # too many at once: drop it
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address) -> None:    # a dropped connection is not news
        pass


class Phone:
    """The pairing key, the listener, and the photos waiting for an open chat."""

    def __init__(self, data: Path, uploads: Path, clear_old, port: int = 0) -> None:
        self.store, self.uploads, self.clear_old, self.port = data / "phone.json", uploads, clear_old, port
        self.waiting: list[dict] = []
        self.lock = threading.Lock()
        self.server: Listener | None = None
        try:
            key = json.loads(self.store.read_text(encoding="utf-8"))["key"]
            self.key = key if isinstance(key, str) and len(key) >= 20 else None
        except (OSError, ValueError, KeyError, TypeError):
            self.key = None

    # ---- pairing
    def pair(self) -> None:
        if not self.key:
            self.key = secrets.token_urlsafe(18)
            fd = os.open(self.store, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"key": self.key}, f)
        self.start()

    def unpair(self) -> None:
        self.stop()
        self.key = None
        self.store.unlink(missing_ok=True)

    def good(self, key: str) -> bool:
        return bool(self.key) and hmac.compare_digest(key.encode("utf-8", "replace"), self.key.encode("utf-8"))

    # ---- listener
    @property
    def on(self) -> bool:
        return self.server is not None

    def start(self) -> None:
        """Listen, if a phone has been paired. OSError when the port is taken."""
        if self.on or not self.key:
            return
        if not 0 <= self.port <= 65535:
            raise OSError(f"{self.port} is not a port")
        server = Listener(self)
        self.port = server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
        self.server = server

    def stop(self) -> None:
        server, self.server = self.server, None
        if server:
            server.shutdown()
            server.server_close()

    def links(self) -> list[dict]:
        """Where the phone can find this computer: Tailscale first (works anywhere), then the current network."""
        return [{"label": "Tailscale (works anywhere)" if ipaddress.ip_address(ip) in TAILNET else "This Wi-Fi",
                 "url": f"http://{ip}:{self.port}/p/{self.key}"} for ip in addresses()]

    # ---- photos
    def full(self) -> bool:
        return len(self.waiting) >= MAX_WAITING

    def add(self, body: bytes) -> bool:
        self.clear_old()
        with self.lock:
            if self.full():
                return False
            name = f"working-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() // 1000 % 10 ** 6:06d}-{secrets.token_hex(3)}-phone.jpg"
            path = self.uploads / name
            path.write_bytes(body)
            self.waiting.append({"path": str(path), "name": name})
        return True

    def take(self) -> list[dict]:
        with self.lock:
            out, self.waiting = self.waiting, []
        return out


def addresses() -> list[str]:
    """This computer's own addresses: Tailscale if it is connected, and the one that reaches the internet."""
    found: list[str] = []
    try:
        found = [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    tail = [ip for ip in found if ipaddress.ip_address(ip) in TAILNET]
    main: list[str] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:     # picks a route; nothing is sent
        try:
            s.connect(("192.0.2.1", 9))
            main = [s.getsockname()[0]]
        except OSError:
            pass
    return list(dict.fromkeys(tail + [ip for ip in main if not ip.startswith("127.")]))
