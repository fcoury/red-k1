#!/usr/bin/env python3
"""A local app-server stand-in for explicit conversation tests."""

import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "conversation.events"
NOW = int(time.time())
assert "app-server" in sys.argv
assert (ROOT / "demo.txt").is_file()
POLICY = ROOT / "runtime-policy.json"
OPTIONS = json.loads(POLICY.read_text()) if POLICY.is_file() else {}


def record(data):
    with LOG.open("a") as stream:
        stream.write(json.dumps(data, ensure_ascii=False) + "\n")


def send(**fields):
    print(json.dumps(fields), flush=True)


def stored_session(name, title, source, age, here=True):
    return {
        "id": name, "name": title, "preview": "Earlier promptActive editor context from red-buffer://active: hidden",
        "source": "appServer" if source == "red" else source,
        "originator": source, "updatedAt": NOW - age,
        "cwd": str(ROOT if here else ROOT / "other"),
    }


def transcript(name):
    return [{
        "id": "old-turn", "status": "completed",
        "items": [
            {"type": "userMessage", "id": "u1", "content": [
                {"type": "text", "text": f"Question about {name}"},
                {"type": "text", "text": "Active editor context from file:///demo: OMIT THIS"},
            ]},
            {"type": "agentMessage", "id": "a1", "text": f"Earlier answer for {name}."},
        ],
    }]


record(dict(pid=os.getpid(), args=sys.argv[1:]))
threads = 0
thread = ""
counter = 0
models = (ROOT / "models").exists()
for line in sys.stdin:
    msg = json.loads(line)
    record(msg)
    method = msg.get("method")
    params = msg.get("params", {})
    # A failed transfer can leave two provider threads. Route subsequent
    # replies by the request, even if it addressed the older thread.
    if "threadId" in params:
        thread = params["threadId"]
    if "id" not in msg or not method:
        continue
    ident = msg["id"]
    result = {}
    if method == "initialize":
        if OPTIONS:
            record({"method": "fixture/launch", "params": {
                "args": sys.argv[1:], "tag": os.environ.get("RED_FIXTURE_LABEL"),
            }})
        result = {"userAgent": "fixture"}
    elif method == "account/read":
        account = None if (ROOT / "signed-out").exists() else {"type": "chatgpt"}
        result = {"account": account, "requiresOpenaiAuth": True}
    elif method == "config/read":
        result = {"config": {"mcp_servers": OPTIONS.get("servers", {})}, "origins": {}}
    elif method == "configRequirements/read":
        result = {"requirements": OPTIONS.get("requirements")}
    elif method == "model/list":
        result = {"data": [], "nextCursor": None}
        if models:
            if (ROOT / "model-error").exists():
                send(id=ident, error={"code": -32000, "message": "try again"})
                continue
            if (ROOT / "model-wait").exists():
                deadline = time.monotonic() + 10
                while (ROOT / "model-wait").exists() and time.monotonic() < deadline:
                    time.sleep(0.025)
            assert params["includeHidden"] is False
            if not params["cursor"]:
                result = {"data": [
                    {"model": "first", "displayName": "First", "description": "Default choice",
                     "isDefault": True, "defaultReasoningEffort": "high", "supportedReasoningEfforts": []},
                    {"model": "secret", "hidden": True},
                ], "nextCursor": "page-2"}
            else:
                assert params["cursor"] == "page-2"
                result["data"] = [
                    {"model": "first", "displayName": "Duplicate"},
                    {"model": "second", "displayName": "Second", "description": "Another option",
                     "defaultReasoningEffort": "medium", "supportedReasoningEfforts": [
                        {"reasoningEffort": "low", "description": "Short answer"},
                        {"reasoningEffort": "medium", "description": "More analysis"},
                    ]},
                    {"model": "rejected", "displayName": "Rejected", "supportedReasoningEfforts": []},
                ]
    elif method == "thread/list":
        rows = [
            stored_session("trail", "Plan a trail", "red", 7205),
            stored_session("cafe", "Cafe notes", "red", 125),
            stored_session("away", "Project elsewhere", "red", 3800, here=False),
            stored_session("temporary", "Temporary chat", "red", 100) | {"ephemeral": True},
            stored_session("cli-chat", "Terminal tasks", "cli", 250),
            stored_session("third", "", "red", 190000),
            stored_session("local-session", "Former draft", "red", 690000),
        ]
        if (ROOT / "small-pages").exists() and params["limit"] > 50:
            send(id=ident, error={"code": -32099, "message": "frame too large"})
            continue
        if params.get("cursor"):
            assert params["cursor"] == "tail"
            result = {"data": rows[2:], "nextCursor": None}
        else:
            result = {"data": rows[:3], "nextCursor": "tail"}
    elif method == "thread/search":
        rows = []
        if params["searchTerm"].lower() == "orchard":
            rows.append({"thread": stored_session("trail", "Plan a trail", "red", 7205),
                         "snippet": "visit   the orchard"})
        result = {"data": rows, "nextCursor": None}
    elif method == "thread/turns/list":
        if (ROOT / "legacy").exists():
            send(id=ident, error={"code": -32601, "message": "not supported"})
            continue
        if (ROOT / "read-error").exists():
            send(id=ident, error={"code": -32004, "message": "read declined"})
            continue
        if (ROOT / "delay-preview").exists() and params["limit"] == 5:
            time.sleep(0.45)
        result = {"data": transcript(params["threadId"]), "nextCursor": None}
        if (ROOT / "paged").exists() and params["limit"] == 50:
            if params["cursor"] is None:
                result["nextCursor"] = "previous"
            else:
                assert params["cursor"] == "previous"
                result["data"] = transcript("older")
    elif method == "thread/read":
        name = "incorrect" if (ROOT / "mismatch").exists() else params["threadId"]
        result = {"thread": {"id": name, "turns": transcript(name)}}
    elif method == "thread/inject_items":
        if (ROOT / "inject-error").exists():
            send(id=ident, error={"code": -32004, "message": "transfer declined"})
            continue
    elif method in ("thread/resume", "thread/fork"):
        thread = params["threadId"] if method == "thread/resume" else "copy"
        result = {"thread": {"id": thread, "turns": transcript(params["threadId"])}}
    elif method == "thread/start":
        threads += 1
        thread = "local-session" if threads == 1 else f"local-{threads}"
        result = {"thread": {"id": thread}}
        if models:
            result.update(model=params.get("model", "first"), modelProvider="demo",
                          reasoningEffort=params.get("config", {}).get("model_reasoning_effort", "high"))
    elif method == "thread/settings/update":
        if params["model"] == "rejected":
            send(id=ident, error={"code": -32602, "message": "model unavailable"})
            continue
        for name in ("foreign-thread", thread):
            settings = dict(model=params["model"] if name == thread else "wrong", modelProvider="demo",
                            effort=params.get("effort"))
            send(method="thread/settings/updated", params={"threadId": name, "threadSettings": settings})
    elif method == "turn/interrupt":
        send(id=ident, result={})
        send(method="turn/completed", params={
            "threadId": thread, "turn": {"id": params["turnId"], "status": "interrupted", "items": []},
        })
        send(method="item/agentMessage/delta",
             params={"threadId": thread, "turnId": params["turnId"], "delta": "late after stop"})
        continue
    elif method == "turn/start":
        turn_started = time.monotonic_ns()
        counter += 1
        turn = f"turn-{counter}"
        send(id=ident, result={"turn": {"id": turn}})
        prompt = params["input"][0]["text"]
        # Script wire events only. Native command strings and patch bodies
        # are display data. The fixture never executes or applies them.
        scenario = ROOT / "server-events.json"
        if scenario.exists():
            for event in json.loads(scenario.read_text()):
                if "wait_for" in event:
                    for wire in sys.stdin:
                        reply = json.loads(wire)
                        record(reply)
                        if reply.get("id") == event["wait_for"]:
                            break
                elif "barrier" in event:
                    deadline = time.monotonic() + 10
                    while not (ROOT / event["barrier"]).is_file() and time.monotonic() < deadline:
                        time.sleep(0.025)
                else:
                    event["params"] = dict({"threadId": thread, "turnId": turn}, **event.get("params", {}))
                    send(**event)
        script = ROOT / "tool-calls.json"
        if script.is_file():
            results = {}
            for i, item in enumerate(json.loads(script.read_text())):
                tool_id = f"request-{counter}-{i}"
                args = item.get("arguments", {})
                if "from_read" in item:
                    args["expected_revision"] = results[item["from_read"]]["revision"]
                if "from_preview" in item:
                    preview = results[item["from_preview"]]
                    args["plan_id"] = preview.get("plan_id", "missing-plan")
                    if item.get("external_change"):
                        (ROOT / "extra.rs").write_bytes(b"external writer\n")
                if "from_annotations" in item:
                    args["annotation_ids"] = [
                        results[batch]["annotations"][index]["id"]
                        for batch, index in item["from_annotations"]
                    ]
                request = dict(threadId=item.get("threadId", thread), turnId=item.get("turnId", turn),
                               tool=item["tool"], arguments=args, callId=f"call-{i}")
                send(id=tool_id, method="item/tool/call", params=request)
                for wire in sys.stdin:
                    reply = json.loads(wire)
                    record(reply)
                    if reply.get("id") != tool_id:
                        continue
                    if "result" in reply:
                        results[i] = json.loads(reply["result"]["contentItems"][0]["text"])
                    break
        if prompt == "reroute":
            for session, request in ((thread, "old-turn"), ("other-thread", turn), (thread, turn)):
                model = "routed" if session == thread and request == turn else "wrong"
                send(method="model/rerouted", params={
                    "threadId": session, "turnId": request, "toModel": model,
                })
        if prompt in {"await interrupt", "reroute"}:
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
        elapsed = time.monotonic_ns() - turn_started
        send(method="turn/completed", params={
            "threadId": thread, "turn": {"id": turn, "status": "completed", "items": []},
        })
        if OPTIONS.get("measure_tools"):
            (ROOT / "turn.ns").write_text(str(elapsed))
        continue
    send(id=ident, result=result)
