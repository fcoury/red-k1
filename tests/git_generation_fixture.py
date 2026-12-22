#!/usr/bin/env python3
"""Local Codex protocol for Git drafts. No network or repository access."""

import json
from pathlib import Path
import sys

HOME = Path(__file__).resolve().parent
CASE = (HOME / "case").read_text()
assert "app-server" in sys.argv


def record(message):
    with (HOME / "requests.jsonl").open("a") as file:
        file.write(json.dumps(message, ensure_ascii=False) + "\n")


def send(**fields):
    print(json.dumps(fields), flush=True)


def complete(thread, turn):
    def delta(text, source=thread, request=turn):
        send(method="item/agentMessage/delta", params={"threadId": source, "turnId": request, "delta": text})

    if CASE == "routing":
        delta("wrong thread", "other")
        delta("wrong turn", request="stale")
        send(method="turn/completed", params={"threadId": thread, "turn": {"id": "stale", "status": "failed"}})
    if CASE == "tool":
        send(id="probe", method="item/tool/call", params={
            "threadId": thread, "turnId": turn, "tool": "read_file", "arguments": {"path": "sample.rs"},
        })
        # Wait for the refusal while the turn is still running.
        reply = json.loads(next(sys.stdin))
        record(reply)
        assert reply["id"] == "probe" and not reply["result"]["success"], reply
    if CASE == "empty":
        delta("  \n\t")
    elif CASE == "limit":
        delta("x" * 8190)
        delta("雪")
    elif CASE == "fence":
        delta("\n```text\r\nUpdate café 🌊\r\n\r\n")
        delta("Describe staged edits.\r\n```\n")
    else:
        delta("  Update café ")
        delta("🌊\n\nDescribe staged edits.\n")
    status = {"failure": "failed", "interrupt": "interrupted"}.get(CASE, "completed")
    send(method="turn/completed", params={"threadId": thread, "turn": {"id": turn, "status": status}})
    if CASE == "routing":
        delta("late answer")
        send(method="turn/completed", params={"threadId": thread, "turn": {"id": turn, "status": "completed"}})


record({"argv": sys.argv[1:], "cwd": str(Path.cwd())})
count = 0
for line in sys.stdin:
    msg = json.loads(line)
    record(msg)
    method = msg.get("method")
    if "id" not in msg or not method:
        continue
    ident = msg["id"]
    error_at = {"config-error": "config/read", "thread-error": "thread/start", "turn-error": "turn/start"}
    if method == error_at.get(CASE):
        send(id=ident, error={"code": -32000, "message": "Draft unavailable"})
        continue
    result = {}
    if method == "initialize":
        result = {"userAgent": "fixture"}
    elif method == "account/read":
        result = {"requiresOpenaiAuth": True, "account": {"type": "chatgpt"}}
    elif method == "config/read":
        if CASE != "malformed":
            result = {"config": {"mcp_servers": {"files": {"url": "never forward"}}}, "origins": {}}
    elif method == "configRequirements/read":
        feature = {"managed": "hooks", "managed-apps": "apps"}.get(CASE)
        result = {"requirements": {"featureRequirements": {feature: True}} if feature else None}
    elif method == "thread/start":
        count += 1
        result = {"thread": {"id": f"draft-{count}"}}
    elif method == "turn/start":
        turn = f"turn-{count}"
        send(id=ident, result={"turn": {"id": turn, "status": "inProgress"}})
        if CASE != "timeout":
            complete(msg["params"]["threadId"], turn)
        continue
    elif method == "turn/interrupt" and CASE == "timeout":
        # A late answer must never reopen the finished draft.
        complete(msg["params"]["threadId"], msg["params"]["turnId"])
    send(id=ident, result=result)
