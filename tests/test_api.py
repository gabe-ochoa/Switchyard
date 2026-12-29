import json
import tempfile
import threading
import time
import unittest
import uuid
from email.message import Message
from pathlib import Path

from collector import read_session, scan
from switchyard import App, Conflict, Fleet, Store, allowed


class Actions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Fleet()
        self.row = {
            "key": "123",
            "updated": int(time.time()),
            "status": "idle",
            "revision": "a",
            "messages": [{"role": "assistant", "text": "Ready"}],
            "project": "demo",
            "agent": "Codex",
        }
        self.f.publish("mac", [self.row])
        self.sent = []
        self.done = threading.Event()
        self.addCleanup(self.done.set)

        def fake(prompt, resume, model):
            self.sent.append(prompt)
            self.done.wait(2)
            return "Answer"

        self.app = App(Store(Path(self.tmp.name) / "test.db"), self.f, fake)
        self.ids = [self.f.snapshot()[0][0]["id"]]
        preview = self.app.api("/api/preview", {"ids": self.ids})
        self.q = {
            "ids": self.ids,
            "request": str(uuid.uuid4()),
            "version": preview["version"],
            "confirmed": True,
            "question": "Check?",
            "model": "Claude/default",
        }

    def test_denials(self):
        with self.assertRaises(ValueError):
            self.app.api("/api/ask", dict(self.q, confirmed=False))
        self.row["revision"] = "changed"
        with self.assertRaises(Conflict):
            self.app.api("/api/ask", self.q)
        self.f.publish("mac", None)
        with self.assertRaises(Conflict):
            self.app.api("/api/preview", self.q)
        self.assertEqual(self.sent, [])
        h = Message()
        h["Host"] = "lab"
        h["Tailscale-User-Login"] = "owner"
        self.assertTrue(allowed(h, "lab", "owner", False))
        h["Tailscale-User-Login"] = "owner"
        self.assertFalse(allowed(h, "lab", "owner", False))

    def test_job_replay(self):
        first = self.app.api("/api/ask", self.q)
        self.assertEqual(first["id"], self.q["request"])
        self.assertEqual(self.app.api("/api/ask", self.q)["id"], first["id"])
        with self.assertRaises(Conflict):
            self.app.api("/api/ask", dict(self.q, question="Different?"))
        self.done.set()
        for _ in range(100):
            answer = self.app.api("/api/job/" + first["id"])
            if answer["status"] == "finished":
                break
            time.sleep(0.01)
        self.assertEqual(answer["answer"], "Answer")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Ready", self.sent[0])

    def test_discovery(self):
        home = Path(self.tmp.name)
        path = home / ".cursor/projects/demo/agent-transcripts/chat.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                {
                    "role": "user",
                    "message": {"content": [{"type": "text", "text": "hey"}]},
                }
            )
            + "\n"
        )
        (path.parent / "other.jsonl").symlink_to(path)
        self.assertEqual([s["agent"] for s in scan(home, {})], ["Cursor"])
        p = home / "conversation"

        def write(*items):
            p.write_text("".join(json.dumps(i) + "\n" for i in items))
            return read_session(p, "Claude")

        user = {"type": "user", "message": {"content": "Help"}}
        a = {
            "type": "assistant",
            "message": {
                "id": "x",
                "content": [
                    {"type": "thinking", "thinking": "hidden"},
                    {"type": "text", "text": "OK"},
                ],
                "usage": {"input_tokens": 3, "output_tokens": 7},
            },
        }
        result = write(user, a, a, {"type": "cost-state", "totalCostUSD": 1.2})
        self.assertEqual((result["tokens"], result["cost"]), (10, 1.2))
        self.assertNotIn("hidden", str(result))
        self.assertIsNone(write(dict(a, isSidechain=True)))
        self.assertEqual(
            write(user, dict(a, isSidechain=True), a)["messages"], result["messages"]
        )
        self.assertEqual(
            write(
                user,
                a,
                {
                    "type": "user",
                    "message": {
                        "content": [{"type": "tool_result", "content": "secret"}]
                    },
                },
            )["messages"],
            result["messages"],
        )

    def test_fork_requires_one_local_idle_claude(self):
        uid = str(uuid.uuid4())
        self.app.local = "mac"
        self.row.update(uid=uid, agent="Claude")
        q = dict(self.q, fork=uid)
        self.assertTrue(self.app.can_fork(self.f.snapshot()[0][0]))
        for k, v in [("status", "working"), ("automated", True), ("agent", "Codex")]:
            old = self.row.get(k)
            self.row[k] = v
            with self.assertRaises(Conflict):
                self.app.api("/api/ask", q)
            self.row[k] = old
        with self.assertRaises(Conflict):
            self.app.api("/api/ask", dict(q, fork=str(uuid.uuid4())))
        self.app.local = "different"
        with self.assertRaises(Conflict):
            self.app.api("/api/ask", q)
        self.assertEqual(self.sent, [])

    def test_fresh_fork(self):
        from subprocess import TimeoutExpired
        from unittest.mock import patch

        from switchyard import context

        home = Path(self.tmp.name)
        uid = str(uuid.uuid4())
        source = home / ".claude/projects/test" / (uid + ".jsonl")
        source.parent.mkdir(parents=True)
        line = (
            json.dumps(
                {"type": "assistant", "sessionId": uid, "message": {"content": "Ready"}}
            )
            + "\n"
        )
        source.write_text(line)
        with patch("switchyard.Path.home", return_value=home):
            with patch("collector.read_session", side_effect=FileNotFoundError):
                self.assertEqual(scan(home, {}), [])
            self.f.publish("mac", scan(home, {}))
            rows = self.f.snapshot()[0]
            ids = [rows[0]["id"]]
            q = dict(self.q, ids=ids, version=context(rows, ids)["version"], fork=uid)
            self.app.local = "mac"

            def attempt(runner):
                self.app.runner = runner
                rid = str(uuid.uuid4())
                self.app.db.claim(rid, ids[0], "x")
                self.app.dispatch(rid, q)
                return self.app.db.receipt(rid)["status"]

            self.assertEqual(
                attempt(lambda text, key: "OK" if key == uid else 1 / 0), "finished"
            )

            def timeout(*_):
                raise TimeoutExpired("claude", 90)

            self.assertEqual(attempt(timeout), "uncertain")

            def missing(*_):
                raise FileNotFoundError()

            self.assertEqual(attempt(missing), "failed")
            source.write_text(line + line)
            self.assertEqual(attempt(lambda *_: "wrong"), "failed")
