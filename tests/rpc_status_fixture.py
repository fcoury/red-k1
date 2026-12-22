"""A disposable RPC plugin. Route each numbered fixture to the running host."""

import json
from pathlib import Path
import sys
import time

root = Path(Path(__file__).with_name("fixture-root").read_text())
cases = json.loads((root / "statusline-cases.json").read_bytes())
command = sys.argv[1]


def send(**fields):
    print(json.dumps({"jsonrpc": "2.0", **fields}), flush=True)


for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    if method == "initialize":
        (root / f"{command}-methods.json").write_text(json.dumps(msg["params"]["host_methods"]))
        send(
            id=msg["id"],
            result={
                "protocol_version": 1,
                "commands": [{"name": command, "metadata": {"title": command, "arguments": True}}],
                "events": [],
            },
        )
    elif method == "command/execute":
        i = int(msg["params"]["raw_args"])
        owner, method, params = cases[i]
        assert command == owner
        request = f"status-{i}"
        send(id=request, method=method, params=params)
        response = json.loads(next(sys.stdin))
        assert response["id"] == request
        temp = root / (request + ".tmp")
        temp.write_text(json.dumps(response))
        temp.rename(temp.with_suffix(".json"))
        # Let the message and issue requests own the foreground row.
        result = {"message": f"reply {i} ready"} if method.startswith("red/Statusline") else {}
        send(id=msg["id"], result=result)
        if params == {"text": "Z disconnect"}:
            stop = time.monotonic() + 5
            while not (root / "disconnect").is_file() and time.monotonic() < stop:
                time.sleep(0.01)
            break
    elif method == "shutdown":
        send(id=msg["id"], result=None)
    elif method == "exit":
        break
