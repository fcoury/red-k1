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


def receive():
    while True:
        raw = sys.stdin.readline()
        if not raw:
            return None
        message = json.loads(raw)
        method = message.get("method")
        if method not in ("document/event", "panel/event", "picker/event"):
            return message
        kind = method.split("/")[0]
        with (root / f"{command}-{kind}-events.jsonl").open("a") as output:
            print(json.dumps(message), file=output)


def resolve(value):
    if isinstance(value, list):
        return [resolve(v) for v in value]
    if isinstance(value, dict):
        if list(value) == ["$response"]:
            step, key = value["$response"]
            response = json.loads((root / f"status-{step}.json").read_bytes())
            return (response.get("result") or {}).get(key, "missing")
        return {key: resolve(item) for key, item in value.items()}
    return value


while (msg := receive()) is not None:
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
        settled = isinstance(params, dict) and params.pop("$settled", False)
        if method.startswith("red/Document"):
            if isinstance(params, dict) and params.pop("$during", None):
                (root / f"waiting-{i}").touch()
                deadline = time.monotonic() + 8
                while not (root / f"send-{i}").exists():
                    if time.monotonic() >= deadline:
                        raise TimeoutError(i)
                    time.sleep(0.01)
            params = resolve(params)
        # Multiple picker requests from one command exercise replacement
        # without entering an editor command through an open picker.
        batch = method == "red/PickerOpen" and isinstance(params, dict) and "$batch" in params
        answers = []
        for index, data in enumerate(params["$batch"] if batch else [params]):
            token = f"{request}-{index}" if batch else request
            send(id=token, method=method, params=data)
            response = receive()
            assert response["id"] == token
            answers.append(response)
        response = answers if batch else answers[0]
        temp = root / (request + ".tmp")
        temp.write_text(json.dumps(response))
        temp.rename(temp.with_suffix(".json"))
        # Let the message and issue requests own the foreground row.
        result = {"message": f"reply {i} ready"} if method.startswith("red/Statusline") or settled else {}
        send(id=msg["id"], result=result)
        if params == {"text": "Z disconnect"} or (
            method == "red/PickerOpen" and isinstance(params, dict) and params.get("title") == "to disconnect"
        ):
            stop = time.monotonic() + 5
            while not (root / "disconnect").is_file() and time.monotonic() < stop:
                time.sleep(0.01)
            break
    elif method == "shutdown":
        send(id=msg["id"], result=None)
    elif method == "exit":
        break
