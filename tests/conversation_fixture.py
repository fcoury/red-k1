#!/usr/bin/env python3
"""A local app-server stand-in for explicit conversation tests."""

import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "conversation.events"
assert "app-server" in sys.argv
assert (ROOT / "demo.txt").is_file()


def record(data):
    with LOG.open("a") as stream:
        stream.write(json.dumps(data, ensure_ascii=False) + "\n")


def send(**fields):
    print(json.dumps(fields), flush=True)


record(dict(pid=os.getpid(), args=sys.argv[1:]))
thread = "local-session"
counter = 0
for line in sys.stdin:
    msg = json.loads(line)
    record(msg)
    method = msg.get("method")
    params = msg.get("params", {})
    if "id" not in msg or not method:
        continue
    ident = msg["id"]
    result = {}
    if method == "initialize":
        result = {"userAgent": "fixture"}
    elif method == "account/read":
        account = None if (ROOT / "signed-out").exists() else {"type": "chatgpt"}
        result = {"account": account, "requiresOpenaiAuth": True}
    elif method == "config/read":
        result = {"config": {"mcp_servers": {}}, "origins": {}}
    elif method == "configRequirements/read":
        result = {"requirements": None}
    elif method == "model/list":
        result = {"data": [], "nextCursor": None}
    elif method == "thread/start":
        result = {"thread": {"id": thread}}
    elif method == "turn/interrupt":
        send(id=ident, result={})
        send(method="turn/completed", params={
            "threadId": thread, "turn": {"id": params["turnId"], "status": "interrupted", "items": []},
        })
        send(method="item/agentMessage/delta",
             params={"threadId": thread, "turnId": params["turnId"], "delta": "late after stop"})
        continue
    elif method == "turn/start":
        counter += 1
        turn = f"turn-{counter}"
        send(id=ident, result={"turn": {"id": turn}})
        prompt = params["input"][0]["text"]
        if prompt == "await interrupt":
            send(method="item/agentMessage/delta",
                 params={"threadId": thread, "turnId": turn, "delta": "Partial answer"})
            continue
        if prompt == "hold":
            deadline = time.monotonic() + 10
            while not (ROOT / "release").exists() and time.monotonic() < deadline:
                time.sleep(0.025)
        if prompt == "stale":
            for session, request in ((thread, "stale-id"), ("other-thread", turn)):
                send(method="item/agentMessage/delta",
                     params={"threadId": session, "turnId": request, "delta": "wrong response"})
                send(method="turn/completed", params={
                    "threadId": session, "turn": {"id": request, "status": "failed"},
                })
            send(id="request-1", method="unknown/tool/request",
                 params={"threadId": thread, "turnId": turn})
        for piece in ("Fixture ", f"answer {counter}."):
            send(method="item/agentMessage/delta",
                 params={"threadId": thread, "turnId": turn, "delta": piece})
        send(method="item/completed", params={
            "threadId": thread, "turnId": turn,
            "item": {"type": "agentMessage", "text": f"Fixture answer {counter}.", "id": f"item-{counter}"},
        })
        send(method="turn/completed", params={
            "threadId": thread, "turn": {"id": turn, "status": "completed", "items": []},
        })
        continue
    send(id=ident, result=result)
