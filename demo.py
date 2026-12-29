import threading
import time


def seed(fleet, db):
    data = [
        (
            "Claude",
            "Switch search to the new index",
            "atlas",
            "waiting",
            "feat/search-index",
            53480,
            "The index is ready. The last migration test passed on 12,000 records. Should I keep the existing index for rollback?",
        ),
        (
            "Codex",
            "Add keyboard shortcuts to the timeline",
            "studio",
            "working",
            "feat/timeline",
            31830,
            "I added shortcuts for playback and frame stepping. I’m checking focus behavior inside the inspector.",
        ),
        (
            "Gemini",
            "Retry failed webhook deliveries",
            "relay",
            "working",
            "fix/webhook-retry",
            27904,
            "The retry budget now resets after a successful delivery. I’m checking how the queue handles timeouts.",
        ),
        (
            "Codex",
            "Fix flaky deployment checks",
            "homelab",
            "error",
            "ci/probes",
            16409,
            "The readiness check timed out waiting for the demo service.",
        ),
        (
            "Claude",
            "Move media uploads to object storage",
            "studio",
            "idle",
            "feat/storage",
            81493,
            "Uploads now use signed requests. All 28 integration checks passed.",
        ),
        (
            "Codex",
            "Reduce dashboard load time",
            "atlas",
            "idle",
            "perf/queries",
            37510,
            "Removed two duplicate queries and added coverage for cached responses.",
        ),
        (
            "Claude",
            "Document the new event format",
            "relay",
            "idle",
            "docs/events",
            12903,
            "Added request and response examples.",
        ),
        (
            "Cursor",
            "Update the color tokens",
            "studio",
            "idle",
            "design/dark",
            None,
            "Updated the shared palette.",
        ),
        (
            "Codex",
            "Split the billing worker",
            "atlas",
            "idle",
            "main",
            6812,
            "The worker now has its own entry point.",
        ),
    ]
    hosts = {"mini": [], "laptop": []}
    for i, (agent, title, project, status, branch, tokens, result) in enumerate(data):
        host = "laptop" if i in (2, 4, 6) else "mini"
        hosts[host].append(
            {
                "key": i,
                "agent": agent,
                "title": title,
                "project": project,
                "status": status,
                "branch": branch,
                "updated": int(time.time())
                - [18, 24, 57, 263, 820, 1200, 2600, 3120, 4800][i],
                "model": {
                    "Claude": "Claude Opus",
                    "Codex": "GPT",
                    "Cursor": "Auto",
                    "Gemini": "Gemini",
                }[agent],
                "uid": "",
                "partial": False,
                "automated": i == 8,
                "revision": str(i),
                "cost": round(tokens / 46000, 2) if agent == "Claude" else None,
                "tokens": tokens,
                "prs": ["https://github.com/example/atlas/pull/42"] if i == 0 else [],
                "messages": [
                    {
                        "role": "user",
                        "text": title
                        + ". Check the existing tests before making changes.",
                    },
                    {"role": "assistant", "text": result},
                ],
            }
        )

    def publish():
        for host, rows in hosts.items():
            fleet.publish(host, rows)

    publish()
    for row, lane in zip(
        fleet.snapshot()[0], ["Review", "Doing", "Doing", "Next", "Done"]
    ):
        db.move(row["id"], lane, 0)

    def tick():
        while True:
            time.sleep(15)
            publish()

    threading.Thread(target=tick, daemon=True).start()
