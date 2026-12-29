"""Exercise the real request parser with a synthetic proxy and no listening port."""

import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from demo import seed
from switchyard import App, Fleet, Handler, Store, demo_answer


class Transport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Store(Path(tmp.name) / "state")
        f = Fleet()
        seed(f, db)
        self.s = SimpleNamespace(
            authority="example.test:8443",
            owner="me",
            revision="abc",
            app=App(db, f, demo_answer, "mini"),
        )

    def request(
        self,
        path,
        login="me",
        proxy=True,
        body=None,
        origin="https://example.test:8443",
    ):
        data = json.dumps(body).encode() if body else b""
        method = "POST" if data else "GET"
        raw = (
            f"{method} {path} HTTP/1.0\r\nHost: example.test:8443\r\n"
            f"Tailscale-User-Login: {login}\r\nOrigin: {origin}\r\n"
            f"Content-Length: {len(data)}\r\nX-Switchyard: 1\r\nContent-Type: application/json\r\n\r\n"
        )
        a, b = socket.socketpair()
        with a, b, patch("switchyard.from_serve", return_value=proxy):
            b.settimeout(2)
            b.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
            a.sendall(raw.encode() + data)

            def run():
                try:
                    Handler(b, ("127.0.0.1", 12345), self.s)
                finally:
                    b.shutdown(socket.SHUT_WR)

            with ThreadPoolExecutor(1) as pool:
                task = pool.submit(run)
                with a.makefile("rb") as f:
                    response = f.read()
                task.result()
        head, content = response.split(b"\r\n\r\n", 1)
        self.assertIn(b"Cache-Control: no-store", head)
        self.assertIn(f"Content-Length: {len(content)}".encode(), head)
        return int(head.split()[1]), content

    def test_access(self):
        code, body = self.request("/healthz", login="")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body), {"ready": True, "revision": "abc"})
        self.assertEqual(self.request("/healthz", proxy=False)[0], 403)
        for route in ["/", "/api/sessions", "/app.js"]:
            self.assertEqual(self.request(route, proxy=False)[0], 403)
            self.assertEqual(self.request(route, login="other")[0], 403)
            self.assertEqual(self.request(route)[0], 200)
        rows = json.loads(self.request("/api/sessions")[1])["sessions"]
        self.assertNotIn("messages", rows[0])
        self.assertIn(
            "messages", json.loads(self.request("/api/session/" + rows[0]["id"])[1])
        )
        move = {"id": rows[0]["id"], "lane": "Next", "rev": rows[0]["rev"]}
        self.assertEqual(
            self.request("/api/move", body=move, origin="https://unknown.test")[0], 403
        )
        self.assertEqual(self.request("/api/move", body=move)[0], 200)
        self.assertEqual(self.request("/api/move", body=move)[0], 409)

    def test_sensitive_question(self):
        status, body = self.request(
            "/api/ask",
            body={
                "confirmed": True,
                "request": "00000000-0000-0000-0000-000000000001",
                "question": "What is the token: refresh flow?",
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("Possible credential", json.loads(body)["error"])

    def test_proxy(self):
        from proxy import from_serve

        peer = ("127.0.0.1", 50000)
        local = ("127.0.0.1", 18765)
        base = "tcp4 0 0 127.0.0.1.50000 127.0.0.1.18765 ESTABLISHED 0 0 "
        root = "0 /opt/homebrew/opt/tailscale/bin/tailscaled"
        for proc, owner, expected in [
            ("tailscaled:1 ", root, True),
            ("tailscaled:1 ", "501 /tmp/tailscaled", False),
            ("python:5 ", root, False),
            ("", root, False),
            ("tailscaled:1 ", "0 /tmp/tailscaled", False),
        ]:
            with patch(
                "proxy.subprocess.check_output", side_effect=[base + proc, owner]
            ):
                self.assertEqual(from_serve(peer, local), expected)

    def test_cli(self):
        from switchyard import answer

        with self.assertRaises(ValueError):
            answer("question", "bad id")
        with (
            patch("providers.executable", return_value="/bin/claude"),
            patch("providers.subprocess.Popen") as run,
        ):
            proc = run.return_value.__enter__.return_value
            proc.communicate.return_value = (b"OK", None)
            proc.returncode = 0
            self.assertEqual(answer("question"), "OK")
            args = run.call_args.args[0]
            self.assertEqual(args[args.index("--tools") + 1], "")
            self.assertEqual(args[args.index("--max-turns") + 1], "1")
            self.assertTrue(
                {
                    "--strict-mcp-config",
                    "--safe-mode",
                    "--no-session-persistence",
                }.issubset(args)
            )
            self.assertNotIn("--resume", args)

    def test_busy_then_resend(self):
        import time
        import uuid

        app = self.s.app
        key = app.fleet.snapshot()[0][0]["id"]
        ids = [key]
        q = {
            "ids": ids,
            "model": "Claude/default",
            "question": "Ready?",
            "confirmed": True,
            "request": str(uuid.uuid4()),
            "version": app.api("/api/preview", {"ids": ids})["version"],
        }
        app.db.claim("earlier", key, "digest")
        status, body = self.request("/api/ask", body=q)
        self.assertEqual(status, 409)
        self.assertTrue(json.loads(body)["rejected"])
        self.assertIsNone(app.db.receipt(q["request"]))
        app.db.update("earlier", "finished", "test")
        q["request"] = str(uuid.uuid4())
        self.assertEqual(self.request("/api/ask", body=q)[0], 200)
        for _ in range(100):
            if app.db.receipt(q["request"])["status"] == "finished":
                break
            time.sleep(0.01)
        self.assertEqual(app.db.receipt(q["request"])["status"], "finished")
        status, body = self.request("/api/ask", body=dict(q, model="Claude/opus"))
        self.assertEqual(status, 409)
        self.assertNotIn("rejected", json.loads(body))
