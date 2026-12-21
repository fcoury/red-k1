#!/usr/bin/env python3
"""Local structured-output fixtures. No network or model calls."""

import json
import os
import sys
import time
from pathlib import Path

LOG = Path("provider.events")


def send(method=None, params=None, id_=None, result=None):
    if method:
        print(json.dumps({"method": method, "params": params}), flush=True)
    else:
        print(json.dumps({"id": id_, "result": result}), flush=True)


def signal_provider(name):
    marker = Path("provider.tmp")
    marker.write_text(str(os.getpid()))
    marker.rename(name)


def main():
    if "--output-format" in sys.argv:
        assert "--tools" in sys.argv and sys.argv[sys.argv.index("--tools") + 1] == ""
        assert "--strict-mcp-config" in sys.argv and "--restricted" in sys.argv
        assert "--no-session-persistence" in sys.argv
        msg = json.loads(sys.stdin.read().splitlines()[-1])
        LOG.write_text(json.dumps(msg))
        print(
            json.dumps(
                {
                    "structured_output": {
                        "message": "Claude fixture",
                        "replacement": "Edited",
                    }
                }
            )
        )
        return
    assert "app-server" in sys.argv
    for line in sys.stdin:
        req = json.loads(line)
        with LOG.open("a") as f:
            f.write(line)
        name = req["method"]
        p = req.get("params", {})
        if "id" not in req:
            continue
        result = {}
        if name == "config/read":
            result = {"config": {"mcp_servers": {"must_be_disabled": {}}}}
        elif name == "configRequirements/read":
            result = {
                "requirements": {
                    "featureRequirements": {"hooks": Path("hooks").exists()}
                }
            }
        elif name == "thread/start":
            assert p["ephemeral"] and p["environments"] == []
            assert p["approvalPolicy"] == "never" and p["sandbox"] == "read-only"
            assert p["config"]["mcp_servers"]["must_be_disabled"]["enabled"] is False
            result = {"thread": {"id": "test"}}
        elif name == "turn/start":
            assert p["environments"] == [] and p["sandboxPolicy"]["type"] == "readOnly"
            info = json.loads(p["input"][0]["text"])
            if info["instruction"] == "missing turn":
                send(id_=req["id"], result={"turn": {}})
                continue
            if info["instruction"] == "reordered":
                send("turn/completed", {"threadId": "test", "turn": {"id": "old", "status": "failed"}})
            send(id_=req["id"], result={"turn": {"id": "turn"}})
            if info["instruction"] == "slow":
                time.sleep(0.5)
            if info["instruction"] == "wait for reconnect":
                signal_provider("provider.pid")
                deadline = time.monotonic() + 45
                while not Path("release").exists():
                    if time.monotonic() >= deadline:
                        raise TimeoutError("disconnected session did not release the proposal")
                    time.sleep(0.05)
            reply = {"message": "Test proposal", "replacement": "Edited"}
            send(
                "item/completed",
                {
                    "threadId": "test",
                    "turnId": "turn",
                    "item": {"type": "agentMessage", "text": json.dumps(reply)},
                },
            )
            if info["instruction"] in ("late", "reordered"):
                wrong = json.dumps({"message": "Stale reply", "replacement": "Wrong"})
                for params in [
                    {"threadId": "test", "turnId": "old"},
                    {"threadId": "another", "turnId": "turn"},
                    {"threadId": "test"},
                ]:
                    send("item/completed", {
                        **params, "item": {"type": "agentMessage", "text": wrong},
                    })
                send("turn/completed", {"threadId": "test", "turn": {"id": "old", "status": "failed"}})
            # The owner can stop this process as soon as it reads the
            # final turn. Signal only after the proposal has been flushed.
            if info["instruction"] == "wait for reconnect":
                signal_provider("provider.sent")
            send(
                "turn/completed",
                {"threadId": "test", "turn": {"id": "turn", "status": "completed"}},
            )
            continue
        send(id_=req["id"], result=result)


if __name__ == "__main__":
    main()
