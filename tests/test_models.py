import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from collector import scan
from switchyard import App, Conflict, Fleet, Store


class Models(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.f = Fleet()
        self.f.publish(
            "mac",
            [
                {
                    "key": 1,
                    "agent": "Codex",
                    "project": "p",
                    "status": "idle",
                    "messages": [{"role": "user", "text": "demo"}],
                    "revision": "v1",
                }
            ],
        )
        self.sent = []

        def runner(text, resume, model):
            self.sent.append((model, resume))
            return "reply"

        self.db = Store(self.home / "db")
        self.app = App(self.db, self.f, runner, "mac")
        ids = [self.f.snapshot()[0][0]["id"]]
        self.q = {
            "ids": ids,
            "version": self.app.api("/api/preview", {"ids": ids})["version"],
            "question": "Ready?",
            "confirmed": True,
            "request": str(uuid.uuid4()),
        }

    def test_routes(self):
        for model in ["Codex/gpt-demo", "Claude/default", "Gemini/gemini-demo"]:
            q = dict(self.q, model=model, request=str(uuid.uuid4()))
            self.app.api("/api/ask", q)
            for _ in range(200):
                r = self.db.receipt(q["request"])
                if r["status"] == "finished":
                    break
                time.sleep(0.01)
            self.assertEqual(r["status"], "finished")
            self.assertEqual(r["model"], model)
            self.assertEqual(self.sent[-1], (model, None))
            with self.assertRaises(Conflict):
                self.app.api("/api/ask", dict(q, model="Claude/opus"))
            self.app.db = Store(self.home / "db")
            self.assertEqual(self.app.api("/api/ask", q), r)
        self.assertEqual(len(self.sent), 3)

    def test_route_rejections(self):
        for changes in [
            {},
            {"model": "Claude/--help"},
            {"model": None},
            {"model": "Gemini/gemini-demo", "fork": "x"},
            {"model": "Codex/gpt-demo", "version": "other"},
        ]:
            with self.assertRaises((ValueError, Conflict)):
                self.app.api("/api/ask", dict(self.q, **changes))
        self.assertIsNone(self.db.receipt(self.q["request"]))
        self.assertEqual(self.sent, [])

    def test_guardian(self):
        root = self.home / ".codex/sessions/2026/10/12"
        root.mkdir(parents=True)
        for source in ["user", "guardian_review", "guardian_review", "user"]:
            uid = str(uuid.uuid4())
            (root / (uid + ".jsonl")).write_text(
                json.dumps(
                    {
                        "type": "session_meta",
                        "payload": {"id": uid, "thread_source": source},
                    }
                )
                + "\n"
                + json.dumps(
                    {
                        "type": "event_msg",
                        "payload": {
                            "type": "user_message",
                            "message": "Same first prompt",
                        },
                    }
                )
                + "\n"
            )
        self.assertEqual(len(scan(self.home, {})), 2)

    def test_gemini(self):
        root = (
            self.home
            / ".gemini/antigravity-cli/brain"
            / str(uuid.uuid4())
            / ".system_generated/logs"
        )
        root.mkdir(parents=True)
        events = [
            {
                "type": "USER_INPUT",
                "source": "USER_EXPLICIT",
                "content": "<USER_REQUEST>Question</USER_REQUEST><ADDITIONAL_METADATA>hidden</ADDITIONAL_METADATA>",
            },
            {"type": "GENERIC", "source": "MODEL", "content": "hidden"},
            {
                "type": "PLANNER_RESPONSE",
                "source": "MODEL",
                "model": "gemini-test",
                "thinking": "hidden",
                "content": "Answer",
                "input_tokens": 5,
                "output_tokens": 7,
                "status": "DONE",
            },
        ]
        for name in ["transcript.jsonl", "transcript_full.jsonl"]:
            (root / name).write_text("".join(json.dumps(e) + "\n" for e in events))
        [row] = scan(self.home, {})
        self.assertEqual(
            (row["agent"], row["title"], row["tokens"], row["status"]),
            ("Gemini", "Question", 12, "idle"),
        )
        self.assertNotIn("hidden", str(row))
        self.assertEqual(len(row["messages"]), 2)
        root = self.home / ".gemini/tmp/demo/chats"
        root.mkdir(parents=True)
        (root / "session-test.json").write_text(
            json.dumps(
                {
                    "sessionId": str(uuid.uuid4()),
                    "messages": [
                        {"type": "user", "content": [{"text": "Hello"}]},
                        {
                            "type": "gemini",
                            "model": "gemini-demo",
                            "content": "Hi",
                            "thoughts": ["hidden"],
                            "tokens": {"total": 22},
                        },
                    ],
                }
            )
        )
        rows = scan(self.home, {})
        self.assertEqual(sorted(r["tokens"] for r in rows), [12, 22])
        self.assertNotIn("hidden", str(rows))

    def test_legacy_receipts(self):
        import sqlite3

        path = self.home / "old"
        con = sqlite3.connect(path)
        with con:
            con.execute(
                "CREATE TABLE jobs(id PRIMARY KEY,target,body,status,answer,started)"
            )
            con.execute(
                "INSERT INTO jobs VALUES('id','session','hash','finished','old answer',123)"
            )
        con.close()
        db = Store(path)
        self.assertEqual(db.receipt("id")["model"], "Claude/default")
        self.assertEqual(db.receipt("id")["answer"], "old answer")
        db.claim("second", "session", "digest", "Gemini/gemini-demo")
        db = Store(path)
        self.assertEqual(db.receipt("second")["status"], "uncertain")
        self.assertEqual(db.receipt("second")["model"], "Gemini/gemini-demo")

    def test_gemini_rejects_wrong_model_and_tool_calls(self):
        from providers import parse_gemini

        init = {
            "event": "init",
            "init": {"model": "demo", "permission_mode": "request-review"},
        }
        done = {
            "event": "result",
            "result": {"num_turns": 1, "status": "SUCCESS", "response": "answer"},
        }
        self.assertEqual(parse_gemini([init, done], "demo"), "answer")
        with self.assertRaises(ValueError):
            parse_gemini([init, done], "other")
        with self.assertRaises(ValueError):
            parse_gemini(
                [
                    init,
                    {"event": "step_update", "step_update": {"step_type": "tool"}},
                    done,
                ],
                "demo",
            )

    def test_codex_rejects_tool_events(self):
        from providers import parse_codex

        ok = {"type": "item.completed", "item": {"type": "agent_message", "text": "OK"}}
        done = {"type": "turn.completed"}
        self.assertEqual(parse_codex([{"type": "turn.started"}, ok, done]), "OK")
        with self.assertRaises(ValueError):
            parse_codex(
                [
                    {"type": "item.completed", "item": {"type": "command_execution"}},
                    ok,
                    done,
                ]
            )

    def test_fork_never_changes_provider(self):
        self.f.hosts["mac"][0][0].update(agent="Claude", uid="123")
        q = dict(self.q, fork="123", model="Gemini/gemini-demo")
        with self.assertRaises(Conflict):
            self.app.api("/api/ask", q)
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.db.receipt(q["request"]))

    def test_failed_provider_no_fallback(self):
        def failed(text, resume, model):
            self.sent.append(model)
            raise RuntimeError

        self.app.runner = failed
        q = dict(self.q, model="Gemini/gemini-demo")
        self.app.api("/api/ask", q)
        for _ in range(100):
            if self.db.receipt(q["request"])["status"] == "failed":
                break
            time.sleep(0.01)
        self.assertEqual(self.app.api("/api/ask", q)["status"], "failed")
        self.assertEqual(self.sent, ["Gemini/gemini-demo"])
