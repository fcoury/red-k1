"""A disposable worker that records the host's requests until exit."""

import json
from pathlib import Path
import sys
import time

root = Path(Path(__file__).with_name("fixture-root").read_text())
command = sys.argv[1]
settings = json.loads((root / "statusline-cases.json").read_bytes())
mode = settings["behavior"]
records = root / f"{command}.jsonl"


def record(data):
    with records.open("a") as stream:
        print(json.dumps(data), file=stream)


def reply(key, result):
    print(json.dumps({"jsonrpc": "2.0", "id": key, "result": result}), flush=True)


for line in sys.stdin:
    message = json.loads(line)
    method = message.get("method")
    if method is None:
        record({"reply": message["id"]})
        continue
    key = message.get("id")
    params = message["params"]
    if method == "initialize":
        record({"method": method, "id": key, "versions": params["protocol_versions"]})
        declaration = {"name": command, "metadata": {"title": command, "arguments": True}}
        if mode == "activate-late":
            time.sleep(1.5)
        reply(key, {"protocol_version": 1, "commands": [declaration], "events": []})
    elif method == "command/execute":
        record({"method": method, "id": key, "command": params["name"]})
        if mode != "in-flight":
            reply(key, {"message": f"Active {command}"})
    elif method == "shutdown":
        record(message)
        if mode == "unanswered":
            continue
        if mode == "slow":
            time.sleep(0.15)
        if mode == "reject":
            print(
                json.dumps({"jsonrpc": "2.0", "id": key, "error": {"code": -32003, "message": "refused"}}),
                flush=True,
            )
            continue
        if mode == "stale":
            reply(str(int(key) - 1), {"message": "late"})
        if mode == "during":
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "teardown",
                        "method": "red/StorageSet",
                        "params": {"key": "late", "value": 12},
                    }
                ),
                flush=True,
            )
        reply(key, {"ok": True} if mode == "non-null" else None)
    elif method == "exit":
        record(message)
        if mode == "linger":
            time.sleep(5)
        break
    else:
        record(message)
