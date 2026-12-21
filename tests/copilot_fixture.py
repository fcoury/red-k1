"""Offline inline completion server. Record only data from disposable test files."""

import json
from pathlib import Path
import sys


def send(**msg):
    body = json.dumps({"jsonrpc": "2.0", **msg}, ensure_ascii=False).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    sys.stdout.buffer.flush()


def listen():
    stream = sys.stdin.buffer
    while True:
        length = None
        while line := stream.readline():
            if line == b"\r\n":
                break
            key, val = line.decode().strip().split(":", 1)
            if key.lower() == "content-length":
                length = int(val)
        if not line or length is None:
            return
        yield json.loads(stream.read(length))


def main():
    log = Path(sys.argv[1])
    mode = sys.argv[2] if len(sys.argv) > 2 else "normal"
    pending = None
    with log.open("a", encoding="utf-8") as out:
        for msg in listen():
            out.write(json.dumps(msg, ensure_ascii=False) + "\n")
            out.flush()
            method = msg.get("method")
            if method == "exit":
                return
            if method == "$/cancelRequest" and pending is not None:
                send(id=pending, result={"items": [{"insertText": "stale"}]})
                pending = None
            if method == "initialized":
                send(method="workspace/configuration", id="settings", params={"items": [
                    {"section": "telemetry.telemetryLevel"}, {"section": "other"}, {},
                ]})
                send(method="didChangeStatus", params={"message": "Fixture ready"})
                if mode == "prompts":
                    for serial in ("first", 41):
                        send(id=serial, method="window/showMessageRequest", params={
                            "message": f"Question {serial}",
                            "actions": [{"title": "One", "extra": 1}, {"title": "Two", "extra": 2}],
                        })
                    send(id="open", method="window/showDocument", params={"uri": "file:///not-used"})
                    send(id="edit", method="workspace/applyEdit", params={"edit": {}})
            if not method or "id" not in msg:
                continue
            result = None
            if method == "initialize":
                result = {"capabilities": {"textDocumentSync": 1}}
            elif method == "textDocument/inlineCompletion":
                if mode == "delayed":
                    pending = msg["id"]
                    continue
                command = "github.copilot.didAcceptCompletionItem"
                if mode == "bad":
                    command = "unknown"
                item = {
                    "insertText": "suggested", "providerData": {"marker": "fixture"},
                    "command": {"command": command, "arguments": [42]},
                }
                if mode == "prefix":
                    item["insertText"] = "🌿fix\nnext"
                    item["range"] = {
                        "start": {"line": 0, "character": 0},
                        "end": {"line": 0, "character": 2},
                    }
                if mode == "suffix":
                    item["insertText"] = "call(arg)"
                    item["range"] = {
                        "start": {"line": 0, "character": 0},
                        "end": {"line": 0, "character": 6},
                    }
                result = {"items": [item]}
            elif method == "signIn":
                result = {
                    "userCode": "FAKE-1234",
                    "command": {
                        "command": "github.copilot.finishDeviceFlow" if mode != "bad" else "unknown",
                        "arguments": [{"marker": "offline"}],
                    },
                }
            elif method == "workspace/executeCommand":
                result = {"user": "fixture", "status": "OK"}
            send(id=msg["id"], result=result)


if __name__ == "__main__":
    main()
