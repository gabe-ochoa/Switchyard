"""A self-contained, read-only worker. Also sent to configured SSH hosts on stdin."""

import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

PR = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9]\d*\b")
UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
SECRET = re.compile(r"""(?ix)
    -----BEGIN[^\n]*PRIVATE\ KEY-----[\s\S]*?(?:-----END[^\n]*PRIVATE\ KEY-----|$)
    |(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA|AIza|eyJ)[a-z0-9._/-]{12,}
    |(?:bearer\s+|(?:password|passwd|secret|token|api[_-]?key|authorization|cookie)["']?\s*[:=]\s*)[^\n]+
    |https?://[^/\s]+:[^/\s]+@[^\s]+
    """)


def clean(s):
    return SECRET.sub("[redacted]", str(s)).replace("\x00", "").strip()


def digest(x):
    return hashlib.sha256(str(x).encode("utf-8", "replace")).hexdigest()


def read_session(path, agent):
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            return
        limit = 6 * 1024 * 1024
        clipped = st.st_size > limit
        if clipped:
            head = f.read(128 * 1024).splitlines()[:-1]
            f.seek(-limit, 2)
            f.readline(limit)
        else:
            head = []
        raw = f.read(limit)
        lines = head + raw.splitlines()
    bad = not raw.endswith(b"\n")
    branch = model = cwd = uid = title = ""
    status = "unknown"
    messages = []
    prs = set()
    cost = None
    tokens = None
    counts = {}
    automated = False

    def add(role, text):
        nonlocal title
        if not isinstance(text, str):
            return
        text = text.strip()
        if role == "user":
            if text.startswith(
                (
                    "# AGENTS.md instructions",
                    "<environment_context>",
                    "<system-reminder>",
                    "<local-command",
                    "<permissions instructions>",
                    "<turn_aborted>",
                )
            ):
                return
            if "# My request:" in text:
                text = text.split("# My request:", 1)[1]
        text = clean(
            re.sub(r"<image name=.*?</image>", "[image]", text, flags=re.DOTALL)
        )
        if not text:
            return
        prs.update(PR.findall(text))
        if role == "user" and not title:
            title = " ".join(text.split())[:150]
        item = {"role": role, "text": text[:4000] + ("…" if len(text) > 4000 else "")}
        if not messages or item != messages[-1]:
            messages.append(item)

    agy = agent == "Gemini" and path.name == "transcript.jsonl"
    if agy:
        uid = path.parents[2].name
        cwd = "Antigravity"
    if agent == "Gemini" and path.suffix == ".json":
        if clipped:
            return
        try:
            doc = json.loads(raw)
            uid = doc.get("sessionId", "")
            cwd = path.parents[1].name
            lines = [json.dumps(i) for i in doc["messages"]]
            bad = False
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return
    for line in lines:
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            t = d.get("type")
            p = d.get("payload") or {}
            k = p.get("type")
            if agent == "Gemini":
                # Only explicit human input and answer text. Ignore tool, thought and system events.
                if agy:
                    if t == "USER_INPUT" and d.get("source") == "USER_EXPLICIT":
                        match = re.match(
                            r"^\s*<USER_REQUEST>(.*?)</USER_REQUEST>",
                            d.get("content", ""),
                            re.DOTALL,
                        )
                        if match:
                            text = match[1].strip()
                            if text.startswith("Switchyard detached question."):
                                return
                            add("user", text)
                            status = "working"
                    elif t == "PLANNER_RESPONSE" and d.get("source") == "MODEL":
                        model = d.get("model") or model
                        if not d.get("tool_calls"):
                            add("assistant", d.get("content"))
                        if "input_tokens" in d and "output_tokens" in d:
                            counts[d.get("step_index", digest(line))] = int(
                                d["input_tokens"]
                            ) + int(d["output_tokens"])
                        status = (
                            "idle"
                            if d.get("status") == "DONE" and not d.get("tool_calls")
                            else "working"
                        )
                    if d.get("status") in ("ERROR", "CANCELED"):
                        status = "error"
                else:
                    uid = d.get("sessionId") or uid
                    cwd = path.parents[1].name
                    if t not in ("user", "gemini"):
                        continue
                    text = d.get("content", "")
                    if isinstance(text, list):
                        text = "\n".join(
                            i["text"]
                            for i in text
                            if isinstance(i, dict)
                            and isinstance(i.get("text"), str)
                            and not i.get("thought")
                        )
                    add("user" if t == "user" else "assistant", text)
                    if t == "gemini":
                        model = d.get("model") or model
                        total = (d.get("tokens") or {}).get("total")
                        if isinstance(total, int):
                            counts[d.get("id") or digest(line)] = total
                    status = "working" if t == "user" or d.get("toolCalls") else "idle"
                continue
            if t == "session_meta":
                src = p.get("source")
                sub = src.get("subagent") if isinstance(src, dict) else None
                if agent == "Codex" and (
                    p.get("thread_source") == "guardian_review"
                    or isinstance(sub, dict)
                    and sub.get("other") == "guardian"
                ):
                    return
                uid = p.get("id", "")
                cwd = p.get("cwd", "")
                branch = (p.get("git") or {}).get("branch", "")
                automated = p.get("originator") == "codex_exec"
            elif t == "turn_context":
                model = p.get("model", model)
            elif t == "event_msg":
                if k in ("task_started", "user_message", "agent_message"):
                    status = "working"
                if k == "user_message":
                    add("user", p.get("message"))
                if k == "agent_message":
                    add("assistant", p.get("message"))
                if k == "task_complete":
                    status = "idle"
                    add("assistant", p.get("last_agent_message"))
                if k in ("turn_aborted", "error"):
                    status = "error"
                if k in (
                    "request_user_input",
                    "exec_approval_request",
                    "apply_patch_approval_request",
                ):
                    status = "waiting"
                if k == "token_count":
                    usage = (p.get("info") or {}).get("total_token_usage") or {}
                    if isinstance(usage.get("total_tokens"), int):
                        tokens = usage["total_tokens"]
            elif t == "response_item":
                if k == "message" and p.get("role") in ("user", "assistant"):
                    text = "\n".join(
                        i.get("text", "")
                        for i in p.get("content", [])
                        if i.get("type") in ("input_text", "output_text", "text")
                    )
                    add(p["role"], text)
                    status = "idle" if p.get("phase") == "final_answer" else "working"
                if k in ("function_call", "custom_tool_call"):
                    status = (
                        "waiting"
                        if p.get("name") == "request_user_input"
                        else "working"
                    )
                if k in ("function_call_output", "custom_tool_call_output"):
                    status = "working"
            elif t in ("user", "assistant") or (
                agent == "Cursor" and d.get("role") in ("user", "assistant")
            ):
                if d.get("isSidechain"):
                    continue
                uid = d.get("sessionId", uid)
                cwd = d.get("cwd", cwd)
                branch = d.get("gitBranch", branch)
                automated = d.get("entrypoint") == "sdk-cli" or automated
                a = d.get("message", d)
                role = d.get("role", t)
                blocks = a.get("content", [])
                if isinstance(blocks, str):
                    blocks = [{"type": "text", "text": blocks}]
                text = "\n".join(
                    i.get("text", "") for i in blocks if i.get("type") == "text"
                )
                add(role, text)
                status = "working"
                if role == "assistant":
                    model = a.get("model", model)
                    if a.get("usage"):
                        counts[a.get("id") or digest(line)] = sum(
                            int(a["usage"].get(x, 0) or 0)
                            for x in (
                                "input_tokens",
                                "output_tokens",
                                "cache_creation_input_tokens",
                                "cache_read_input_tokens",
                            )
                        )
                    tools = [
                        i.get("name") for i in blocks if i.get("type") == "tool_use"
                    ]
                    if "AskUserQuestion" in tools or "ExitPlanMode" in tools:
                        status = "waiting"
                    elif d.get("isApiErrorMessage") or a.get("stop_reason") == "error":
                        status = "error"
                    elif not tools and text:
                        status = "idle"
            elif t == "pr-link":
                prs.update(PR.findall(d.get("prUrl", "")))
            elif t == "cost-state" and not d.get("hasUnknownModelCost"):
                n = float(d["totalCostUSD"])
                if 0 <= n and math.isfinite(n):
                    cost = n
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
            bad = True
    if not messages:
        return
    if bad or clipped and not raw:
        status = "unknown"
    if counts and not clipped:
        tokens = sum(counts.values())
    if (
        status == "idle"
        and messages[-1]["role"] == "assistant"
        and messages[-1]["text"].endswith("?")
    ):
        status = "waiting"
    if not uid:
        m = UUID.search(path.stem)
        uid = m.group(0) if m else ""
    key = digest((agent, uid, str(path), st.st_dev, st.st_ino))
    project = Path(cwd).name if cwd else path.parent.name
    if not project or project.startswith("-"):
        project = "Workspace"
    return {
        "key": key,
        "uid": uid
        if isinstance(uid, str) and UUID.fullmatch(uid) and (uid in path.stem or agy)
        else "",
        "title": title or messages[0]["text"][:110],
        "project": clean(project)[:90],
        "agent": agent,
        "status": status,
        "branch": clean(branch or "")[:110],
        "model": clean(model or "")[:80],
        "tokens": tokens,
        "cost": cost,
        "updated": int(st.st_mtime),
        "messages": messages[-24:],
        "prs": sorted(prs)[:10],
        "partial": clipped or bad or len(messages) > 24,
        "automated": automated,
        "revision": digest((st.st_size, st.st_mtime_ns, digest(raw))),
    }


def scan(home, cache):
    home = home.resolve()
    seen = set()
    sources = [
        ("Codex", ".codex/sessions", "*/*/*/*.jsonl"),
        ("Claude", ".claude/projects", "*/*.jsonl"),
        ("Cursor", ".cursor/projects", "*/agent-transcripts/**/*.jsonl"),
        (
            "Gemini",
            ".gemini/antigravity-cli/brain",
            "*/.system_generated/logs/transcript.jsonl",
        ),
        ("Gemini", ".gemini/tmp", "*/chats/session-*.json*"),
    ]
    results = []
    keep = set()
    for name, folder, pattern in sources:
        root = home / folder
        if root.resolve() != root:
            continue
        files = []
        for p in root.glob(pattern):
            if p.suffix not in (".json", ".jsonl"):
                continue
            try:
                if p.resolve() != p:
                    continue
                st = p.stat()
            except (OSError, RuntimeError):
                continue
            if stat.S_ISREG(st.st_mode):
                files.append((st.st_mtime_ns, st.st_size, st.st_ino, p))
        for item in sorted(files, reverse=True)[:60]:
            keep.add(item)
            if item not in cache:
                try:
                    cache[item] = read_session(item[-1], name)
                except OSError:
                    continue
            row = cache[item]
            if row:
                key = (name, row["uid"] or row["key"])
                if key not in seen:
                    results.append(row)
                    seen.add(key)
    for key in set(cache) - keep:
        del cache[key]
    return results


if __name__ == "__main__":
    print(json.dumps(scan(Path.home().resolve(), {}), ensure_ascii=True))
