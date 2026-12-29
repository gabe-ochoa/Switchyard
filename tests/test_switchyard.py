import json
import random
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from collector import clean, read_session
from switchyard import Conflict, Fleet, Store, allowed


class State(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "state"
        self.db = Store(self.path)

    def test_oracle(self):
        rng = random.Random(99)
        model = {}
        for _ in range(1000):
            key = str(rng.randrange(10))
            lane, rev = model.get(key, ("", 0))
            for _ in range(4):
                change = rng.choice(["", "Next", "Doing", "Review", "Done"])
                if rev and rng.randrange(3) == 0:
                    with self.assertRaises(Conflict):
                        self.db.move(key, change, rev - 1)
                else:
                    self.db.move(key, change, rev)
                    lane, rev = change, rev + 1
                self.assertEqual(self.db.lanes()[key], (lane, rev))
            model[key] = lane, rev
        self.assertEqual(Store(self.path).lanes(), model)
        with self.assertRaises(ValueError):
            self.db.move("A", "no", 0)

    def test_claim(self):
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(
                sum(pool.map(lambda _: self.db.claim("a", "s", "hash"), range(16))), 1
            )
        with self.assertRaises(Conflict):
            self.db.claim("a", "s", "other")
        with self.assertRaises(Conflict):
            self.db.claim("b", "s", "hash")
        self.db = Store(self.path)
        self.assertEqual(self.db.receipt("a")["status"], "uncertain")
        self.assertFalse(self.db.claim("a", "s", "hash"))
        self.assertTrue(self.db.claim("b", "s", "new"))
        self.db.update("b", "running")
        self.assertEqual(Store(self.path).receipt("b")["status"], "uncertain")

    def test_fleet(self):
        f = Fleet()
        f.publish("one", [{"id": "a", "status": "idle"}])
        f.publish("two", [])
        f.publish("one", None)
        self.assertTrue(f.snapshot()[0][0]["stale"])
        f.publish("one", [])
        self.assertEqual(f.snapshot()[0], [])

    def test_proxy(self):
        h = {
            "Host": "lab",
            "Tailscale-User-Login": "owner",
            "Origin": "https://lab",
            "X-Switchyard": "1",
            "Content-Type": "application/json",
        }
        self.assertTrue(allowed(h, "lab", "owner", True))
        for k in h:
            self.assertFalse(allowed(dict(h, **{k: "bad"}), "lab", "owner", True))

    def test_logs(self):
        p = self.path

        def event(t, **kw):
            return {"type": "event_msg", "payload": dict(type=t, **kw)}

        def scan(*rows):
            p.write_text("".join(json.dumps(x) + "\n" for x in rows))
            return read_session(p, "Codex")

        u = event("user_message", message="test")
        m = event("token_count", info={"total_token_usage": {"total_tokens": 55}})
        a = event("agent_message", message="https://github.com/example/ui/pull/50")
        s = scan(u, a, event("task_complete"), m, m)
        self.assertEqual(s["tokens"], 55)
        self.assertEqual(s["status"], "idle")
        self.assertEqual(len(s["prs"]), 1)
        self.assertEqual(scan(u, event("error"), m)["status"], "error")
        self.assertEqual(scan(u, event("request_user_input"), m)["status"], "waiting")
        self.assertEqual(scan(u, event("request_user_input"), u)["status"], "working")
        self.assertNotIn("examplepassword", clean("password=examplepassword"))

    def test_stale_claim_never_overwrites_or_replays(self):
        self.db.claim("old", "agent", "body")
        self.db.update("old", "running")
        with self.assertRaises(Conflict):
            self.db.claim("new", "agent", "next")
        with self.db.transaction() as db:
            db.execute("UPDATE jobs SET started=started-301 WHERE id='old'")
        self.assertTrue(self.db.claim("new", "agent", "next"))
        self.db.update("old", "finished", "late")
        self.assertEqual(self.db.receipt("old")["status"], "uncertain")
        self.assertFalse(self.db.claim("old", "agent", "body"))
