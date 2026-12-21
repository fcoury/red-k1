"""Local RPC fixture. The harness controls when a plugin command may finish."""

import json
from pathlib import Path
import sys
import time

ROOT = Path(Path(__file__).with_name("fixture-root").read_text())
assert (ROOT / "isolated-probe").is_file()


def send(**fields):
    print(json.dumps({"jsonrpc": "2.0", **fields}), flush=True)


def execute(command):
    name = command["params"]["raw_args"] or ("edit" if (ROOT / "apply").exists() else "allow")
    if name == "ready":
        send(id=command["id"], result={"message": "Fixture online"})
        return
    assert name.isalnum(), name
    if name == "count":
        number = len(list(ROOT.glob("count*.json"))) + 1
        name = f"count{number}"
    send(id="snapshot", method="red/DocumentSnapshot", params={"include_document_id": True})
    for line in sys.stdin:
        data = json.loads(line)
        if data.get("id") == "snapshot":
            break
    else:
        return
    pending = ROOT / f"{name}.tmp"
    pending.write_text(json.dumps(data))
    pending.rename(ROOT / f"{name}.json")
    deadline = time.monotonic() + 15
    while not (ROOT / f"{name}.go").exists():
        if time.monotonic() > deadline:
            raise TimeoutError(name)
        time.sleep(0.02)
    if name == "exit":
        sys.exit(1)
    if name == "edit":
        doc = data["result"]
        first = {"line": 0, "character": 0}
        send(id="change", method="red/DocumentApply", params={
            "document_id": doc["document_id"],
            "expected_revision": doc["revision"],
            "label": "Macro edit",
            "edits": [{"range": {"start": first, "end": first}, "text": "λ", "expected_text": ""}],
        })
        applied = json.loads(next(sys.stdin))
        assert applied["id"] == "change" and applied["result"]["transaction_id"], applied
        (ROOT / "applied").touch()
    if name == "recheck":
        send(id="again", method="red/DocumentSnapshot", params={})
        follow = json.loads(next(sys.stdin))
        assert follow["id"] == "again" and "result" in follow, follow
        (ROOT / "recheck.done").write_bytes(follow["result"]["text"].encode())
    if name == "reject":
        send(id="rejected", method="red/DocumentApply", params={"document_id": "unrelated"})
        response = json.loads(next(sys.stdin))
        assert response["id"] == "rejected" and "error" in response, response
    if name == "invalid":
        send(id=command["id"], result={"message": "approved", "unexpected": 1})
    elif name == "deny":
        send(id=command["id"], error={"code": -32000, "message": "denied"})
    else:
        send(id=command["id"], result={"message": f"approved {name}"})


for line in sys.stdin:
    command = json.loads(line)
    method = command.get("method")
    if method == "initialize":
        send(id=command["id"], result={
            "protocol_version": 1,
            "commands": [{"name": "DocumentProbe", "metadata": {"title": "Probe", "arguments": True}}],
            "events": [],
        })
    elif method == "command/execute":
        execute(command)
    elif method == "shutdown":
        send(id=command["id"], result=None)
    elif method == "exit":
        break
