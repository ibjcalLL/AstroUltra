"""Tests for API defense-in-depth middleware."""
import asyncio
import unittest
from security_middleware import SecurityMiddleware

class SecurityMiddlewareTests(unittest.TestCase):
    async def _ok_app(self, scope, receive, send):
        await receive()
        await send({"type":"http.response.start","status":200,"headers":[]})
        await send({"type":"http.response.body","body":b"ok"})

    def _run(self, middleware, path="/test", body=b"{}", headers=None):
        sent=[]
        delivered=False
        async def receive():
            nonlocal delivered
            if not delivered:
                delivered=True
                return {"type":"http.request","body":body,"more_body":False}
            return {"type":"http.disconnect"}
        async def send(message):
            sent.append(message)
        scope={"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"POST",
            "scheme":"https","path":path,"raw_path":path.encode(),"query_string":b"",
            "headers":headers or [],"client":("203.0.113.9",1234),"server":("localhost",8000)}
        asyncio.run(middleware(scope,receive,send))
        return sent

    def test_security_headers(self):
        sent=self._run(SecurityMiddleware(self._ok_app))
        headers=dict(sent[0]["headers"])
        self.assertEqual(headers[b"x-content-type-options"],b"nosniff")
        self.assertEqual(headers[b"x-frame-options"],b"DENY")
        self.assertIn(b"strict-transport-security",headers)
        self.assertEqual(headers[b"cache-control"],b"no-store")

    def test_declared_oversized_body_is_rejected(self):
        sent=self._run(SecurityMiddleware(self._ok_app,max_body_bytes=4),headers=[(b"content-length",b"10")])
        self.assertEqual(sent[0]["status"],413)

    def test_streamed_oversized_body_is_rejected(self):
        sent=self._run(SecurityMiddleware(self._ok_app,max_body_bytes=4),body=b"12345")
        self.assertEqual(sent[0]["status"],413)

    def test_auth_rate_limit(self):
        middleware=SecurityMiddleware(self._ok_app,auth_limit=1,general_limit=100)
        self.assertEqual(self._run(middleware,path="/customer/auth/login")[0]["status"],200)
        self.assertEqual(self._run(middleware,path="/customer/auth/login")[0]["status"],429)

    def test_health_is_exempt_from_rate_limit(self):
        middleware=SecurityMiddleware(self._ok_app,auth_limit=1,general_limit=1)
        for _ in range(3):
            self.assertEqual(self._run(middleware,path="/health")[0]["status"],200)

if __name__ == "__main__":
    unittest.main()
