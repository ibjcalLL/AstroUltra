"""Defense-in-depth ASGI controls for the AstroUltra API."""
import json, os, time
from collections import defaultdict, deque
from threading import Lock

class SecurityMiddleware:
    def __init__(self, app, max_body_bytes=None, general_limit=None, auth_limit=None):
        self.app = app
        self.max_body_bytes = int(max_body_bytes or os.getenv("ASTRO_MAX_BODY_BYTES", str(1024 * 1024)))
        self.general_limit = int(general_limit or os.getenv("ASTRO_RATE_LIMIT_PER_MINUTE", "300"))
        self.auth_limit = int(auth_limit or os.getenv("ASTRO_AUTH_RATE_LIMIT_PER_MINUTE", "20"))
        self._requests = defaultdict(deque)
        self._lock = Lock()
        self._operations = 0
        self._auth_prefixes = ("/admin/auth/", "/customer/auth/")

    @staticmethod
    def _headers(scope):
        headers = [
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"no-referrer"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
            (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
            (b"cross-origin-resource-policy", b"same-origin"),
            (b"cache-control", b"no-store"),
        ]
        if os.getenv("ASTRO_ENV", "").strip().lower() == "production" or scope.get("scheme") == "https":
            headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        return headers

    async def _respond(self, scope, send, status, detail, extra_headers=()):
        body = json.dumps({"detail": detail}).encode("utf-8")
        headers = self._headers(scope) + [(b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii"))] + list(extra_headers)
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    def _allow(self, scope):
        path = scope.get("path", "/")
        if path == "/health":
            return True
        client = scope.get("client")
        # Do not trust X-Forwarded-For supplied by clients. Enforce limits at the edge too.
        address = str(client[0]) if client else "unknown"
        auth = path.startswith(self._auth_prefixes)
        limit = self.auth_limit if auth else self.general_limit
        key = (address, "auth" if auth else "general")
        now = time.monotonic()
        with self._lock:
            bucket = self._requests[key]
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            self._operations += 1
            if self._operations % 1024 == 0:
                stale = [k for k, v in self._requests.items() if not v or v[-1] <= now - 60]
                for old_key in stale:
                    self._requests.pop(old_key, None)
        return True

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        if not self._allow(scope):
            await self._respond(scope, send, 429, "Too many requests. Please wait and try again.",
                                ((b"retry-after", b"60"),))
            return
        content_length = next((v for n, v in scope.get("headers", []) if n.lower() == b"content-length"), None)
        if content_length:
            try:
                if int(content_length) > self.max_body_bytes:
                    await self._respond(scope, send, 413, "Request body is too large.")
                    return
            except ValueError:
                await self._respond(scope, send, 400, "Invalid Content-Length header.")
                return
        messages, total = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_body_bytes:
                    await self._respond(scope, send, 413, "Request body is too large.")
                    return
                messages.append(message)
                if not message.get("more_body", False):
                    break
        iterator = iter(messages)
        async def replay_receive():
            try:
                return next(iterator)
            except StopIteration:
                return {"type": "http.request", "body": b"", "more_body": False}
        async def secured_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {name.lower() for name, _ in headers}
                for name, value in self._headers(scope):
                    if name not in existing:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)
        await self.app(scope, replay_receive, secured_send)
