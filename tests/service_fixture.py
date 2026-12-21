"""Fixture for deliberately delayed, stale, unsafe and rejected LSP responses."""

import json
import os
import sys
import time
from pathlib import Path


def send(msg):
    data = json.dumps({"jsonrpc": "2.0", **msg}, ensure_ascii=False).encode()
    prefix = b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n"
    sys.stdout.buffer.write(prefix + data)
    sys.stdout.buffer.flush()


def position(n):
    return {"line": 0, "character": n}


def change(start, end, value):
    return {"range": {"start": position(start), "end": position(end)}, "newText": value}


def main():
    log = Path(sys.argv[1])
    uri = None
    while True:
        headers = {}
        while line := sys.stdin.buffer.readline():
            if line == b"\r\n":
                break
            key, value = line.decode().strip().split(":", 1)
            headers[key] = value
        if not line:
            return
        msg = json.loads(sys.stdin.buffer.read(int(headers["Content-Length"])))
        with log.open("a") as out:
            print(json.dumps(msg), file=out)
        method = msg.get("method")
        doc = (msg.get("params") or {}).get("textDocument", {})
        if method == "exit":
            return
        result = None
        if method == "initialize":
            result = {
                "capabilities": {
                    "documentFormattingProvider": True,
                    "hoverProvider": True,
                    "renameProvider": True,
                    "textDocumentSync": {"change": 2, "save": {"includeText": True}},
                }
            }
        elif method == "initialized" and os.environ.get("RED_TEST_SETTINGS") == "yes":
            send(
                {
                    "id": "config-test",
                    "method": "workspace/configuration",
                    "params": {
                        "items": [
                            {"section": "demo.nested"},
                            {"section": "demo.flat"},
                            {"section": "absent"},
                            {},
                        ]
                    },
                }
            )
        elif method == "textDocument/didOpen":
            uri = doc["uri"]
            diagnostics = [{
                "range": change(0, 2, "")["range"],
                "message": "fixture diagnostic",
                "severity": 1,
            }]
            if len(sys.argv) > 2:
                diagnostics = json.loads(Path(sys.argv[2]).read_text())
            send(
                {
                    "method": "textDocument/publishDiagnostics",
                    "params": {
                        "uri": uri,
                        "version": doc["version"],
                        "diagnostics": diagnostics,
                    },
                }
            )
        elif method == "textDocument/inlineCompletion":
            result = {
                "items": [
                    {"insertText": "suggested", "range": change(0, 0, "")["range"]}
                ]
            }
        elif method == "textDocument/formatting":
            time.sleep(0.25)
            result = [change(2, 5, "abc")]
        elif method == "textDocument/rename":
            other = "file:///other.rs"
            if msg["params"]["newName"] == "group":
                other = Path("second.rs").resolve().as_uri()
            result = {
                "changes": {
                    doc["uri"]: [change(2, 5, "z")],
                    other: [change(0, 1, "x")],
                }
            }
        elif method == "textDocument/hover":
            result = {"contents": {"kind": "plaintext", "value": "example function"}}
        elif method == "textDocument/definition":
            result = {"uri": uri, "range": change(2, 2, "")["range"]}
        if "id" in msg and method:
            send({"id": msg["id"], "result": result})


if __name__ == "__main__":
    main()
