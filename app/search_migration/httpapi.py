"""Real TCP HTTP adapter built on ThreadingHTTPServer.

The adapter owns no business logic. A handler table is injected by the
service layer through register_handlers, and each route delegates to
the registered callable. Because dispatch goes through those injected
callbacks, swapping the indexing or ranking implementation underneath
the service changes HTTP behaviour with no adapter edits.
Threading model: ThreadingHTTPServer handles each connection on its
own thread and daemon threads are enabled so shutdown never waits on a
stuck client. Responses always carry an explicit content length, which
keeps HTTP/1.1 keep alive framing unambiguous for urllib and browser
clients alike. Unknown routes and missing handlers surface as the same
404 payload shape as a missing document.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .errors import NotFoundError, error_payload
from .serialization import parse_json_body

ROUTES = (
    ("GET", "/health"),
    ("GET", "/search"),
    ("GET", "/stats"),
    ("GET", "/documents/"),
    ("POST", "/migrate"),
    ("POST", "/search"),
    ("POST", "/validate"),
)


class HandlerRegistry:
    """Mutable route table filled by the service after construction."""

    def __init__(self):
        self._handlers = {}

    def register(self, name, handler):
        self._handlers[name] = handler
        return handler

    def register_all(self, handlers):
        for name, handler in handlers.items():
            self.register(name, handler)
        return self

    def get(self, name):
        handler = self._handlers.get(name)
        if handler is None:
            raise NotFoundError("route handler not registered: %s" % name)
        return handler

    def names(self):
        return sorted(self._handlers)


def _first(query, name, default=None):
    values = query.get(name)
    return values[0] if values else default


def make_handler_class(registry):
    class IndexRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "SearchMigration/3.0.0"

        def log_message(self, format, *args):
            return

        def _send_json(self, status, payload):
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _dispatch(self, name, *args, **kwargs):
            try:
                payload = registry.get(name)(*args, **kwargs)
                status = 200
                if isinstance(payload, tuple):
                    status, payload = payload
                self._send_json(status, payload)
            except Exception as exc:
                status, payload = error_payload(exc)
                self._send_json(status, payload)

        def _read_body(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            return parse_json_body(raw)

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == "/health":
                self._dispatch("health")
            elif parsed.path == "/stats":
                self._dispatch("stats")
            elif parsed.path == "/search":
                self._dispatch(
                    "search",
                    _first(query, "q", ""),
                    category=_first(query, "category"),
                    locale=_first(query, "locale"),
                    offset=int(_first(query, "offset", "0")),
                    limit=int(_first(query, "limit", "10")),
                )
            elif parsed.path.startswith("/documents/"):
                doc_id = unquote(parsed.path[len("/documents/"):])
                self._dispatch("document", doc_id)
            else:
                self._dispatch("missing", parsed.path)

        def do_POST(self):
            parsed = urlparse(self.path)
            try:
                body = self._read_body()
            except Exception as exc:
                status, payload = error_payload(exc)
                self._send_json(status, payload)
                return
            if parsed.path == "/migrate":
                self._dispatch("migrate", body)
            elif parsed.path == "/search":
                self._dispatch(
                    "search",
                    body.get("query", ""),
                    category=body.get("category"),
                    locale=body.get("locale"),
                    offset=int(body.get("offset", 0)),
                    limit=int(body.get("limit", 10)),
                )
            elif parsed.path == "/validate":
                self._dispatch("validate", body)
            else:
                self._dispatch("missing", parsed.path)

    return IndexRequestHandler


def create_server(host, port, registry):
    """Bind a ThreadingHTTPServer to a real TCP socket."""
    server = ThreadingHTTPServer((host, int(port)), make_handler_class(registry))
    server.daemon_threads = True
    return server


def route_table():
    return [{"method": method, "path": path} for method, path in ROUTES]
