"""A local formatter with a gate before initialization or the first edit."""

import json
import os
from pathlib import Path
import sys
import time

from agent_language_fixture import incoming
from service_fixture import change, send


def gate(root, phase, server):
    (root / f"waiting-{server}-{phase}").touch()
    deadline = time.monotonic() + 10
    while not (root / "release").exists():
        if time.monotonic() > deadline:
            raise TimeoutError(phase)
        time.sleep(0.01)


def serve(root, case, server):
    count = 0
    for message in incoming():
        method = message.get("method")
        with (root / server).open("a") as out:
            print(json.dumps(message), file=out)
        if method == "exit":
            return
        if not method or "id" not in message:
            continue
        reply = {"id": message["id"], "result": None}
        if method == "initialize":
            if case == "initialize" and server == "python":
                gate(root, case, server)
            caps = {"textDocumentSync": {"change": 1, "save": {"includeText": True}}}
            if case != "unsupported":
                caps["documentFormattingProvider"] = True
            reply["result"] = {"capabilities": caps}
        elif method == "shutdown" and case == "slow-shutdown":
            # A progress notification must not satisfy a pending shutdown.
            send({"method": "$/progress", "params": {"token": 1, "value": {"kind": "end"}}})
            time.sleep(0.35)
            stream = sys.stdin.buffer
            os.set_blocking(stream.fileno(), False)
            if stream.peek(1):
                (root / "early-exit").touch()
            os.set_blocking(stream.fileno(), True)
            (root / ("replied-" + server)).touch()
        elif method == "textDocument/formatting":
            count += 1
            if count == 1 and case in ("hold", "stale", "cursor", "race", "repeat", "switch", "force-later"):
                gate(root, "format", server)
            if case == "error":
                reply = {"id": message["id"], "error": {"code": -32603, "message": "fixture failure"}}
            elif case == "malformed":
                reply["result"] = {"bad": True}
            elif case == "invalid":
                reply["result"] = [change(200, 203, "invalid")]
            elif case == "overlap":
                reply["result"] = [change(2, 4, "a"), change(3, 5, "b")]
            elif case == "empty":
                reply["result"] = []
            elif case != "null":
                reply["result"] = [change(2, 5, server)]
        send(reply)


if __name__ == "__main__":
    serve(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
