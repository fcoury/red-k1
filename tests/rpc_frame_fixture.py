"""Send one test frame, then a normal host request to check connection liveness."""

import json
from pathlib import Path
import sys

root = Path(Path(__file__).with_name("fixture-root").read_text())
case = json.loads((root / "statusline-cases.json").read_bytes())
command = sys.argv[1]


def send(**fields):
    print(json.dumps({"jsonrpc": "2.0", **fields}), flush=True)


def report(answers):
    temporary = root / "received.tmp"
    temporary.write_text(json.dumps(answers))
    temporary.rename(root / "received.json")


def probe(request):
    message = case.get("message")
    if isinstance(message, dict):
        if message.get("id") == "$current":
            message["id"] = request
        elif message.get("id") == "$other-type":
            message["id"] = int(request) if isinstance(request, str) else str(request)
    (root / "command-id.json").write_text(json.dumps(request))
    data = json.dumps(message, separators=(",", ":")).encode()
    if "raw" in case:
        data = case["raw"].encode()
    if case.get("bad_utf8"):
        data = b"\xff"
    if "bytes" in case:
        data += b" " * (case["bytes"] - len(data) - 1)
    if case.get("partial"):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        raise SystemExit(0)
    sys.stdout.buffer.write(data + (b"\r\n" if case.get("crlf") else b"\n"))
    sys.stdout.buffer.flush()
    if case.get("current"):
        return
    send(id="barrier", method="red/StatuslineClear", params={})
    answers = []
    for line in sys.stdin:
        reply = json.loads(line)
        if "method" in reply:
            continue
        if reply.get("id") == "barrier":
            assert reply["result"] is None
            report(answers)
            send(id=request, result={"message": "Frame accepted"})
            return
        answers.append(reply)


for line in sys.stdin:
    request = json.loads(line)
    method = request.get("method")
    if method == "initialize":
        metadata = {"title": command, "arguments": True}
        send(
            id=request["id"],
            result={"protocol_version": 1, "commands": [{"name": command, "metadata": metadata}], "events": []},
        )
    elif method == "command/execute":
        if request["params"]["raw_args"] == "ready":
            send(id=request["id"], result={"message": "Protocol ready"})
        else:
            probe(request["id"])
    elif method == "shutdown":
        send(id=request["id"], result=None)
    elif method == "exit":
        break
