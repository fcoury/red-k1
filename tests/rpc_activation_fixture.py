"""Trace negotiation, command arguments and event order in an isolated package."""

import json
from pathlib import Path
import sys
import time

root = Path(Path(__file__).with_name("fixture-root").read_text())
command = sys.argv[1]
control = json.loads((root / "statusline-cases.json").read_bytes())
mode = control["case"]


def record(item):
    with (root / "calls.jsonl").open("a") as stream:
        print(json.dumps(item), file=stream)


def result(message, data):
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": data}), flush=True)


def wait():
    stop = time.monotonic() + 9
    while not (root / "release").exists() and time.monotonic() < stop:
        time.sleep(0.01)


for line in sys.stdin:
    message = json.loads(line)
    kind = message.get("method")
    if kind == "initialize":
        init = message["params"].copy()
        if mode != "methods":
            init.pop("host_methods")
        record([kind, init])
        if control["gated"]:
            wait()
        metadata = {"title": "Test", "arguments": mode != "no-args"}
        cmd = {"name": command, "metadata": metadata}
        activation = {"protocol_version": 1, "commands": [cmd], "events": control["events"]}
        if mode == "missing-events":
            activation["events"] = []
        if mode == "extra-event":
            activation["events"] = ["file:saved"]
        if mode == "duplicate-event":
            activation["events"] = ["file:saved", "file:saved"]
        if mode == "bad-version":
            activation["protocol_version"] = 2
        if mode == "wrong-type":
            activation["protocol_version"] = "1"
        if mode == "unknown-key":
            activation["ignored"] = False
        if mode == "unknown-field":
            cmd["bad"] = True
        if mode == "missing-command":
            activation["commands"] = []
        if mode == "duplicate":
            activation["commands"] = [cmd, cmd]
        if mode == "renamed":
            cmd["name"] = "NotDeclared"
        if mode == "no-metadata":
            del cmd["metadata"]
        if mode == "unknown-meta":
            metadata["mystery"] = True
        if mode == "bad-title":
            metadata["title"] = 123
        if mode == "bad-arguments":
            metadata["arguments"] = "yes"
        if mode == "bad-completions":
            metadata.update(arguments=False, completions=["left", "right"])
        if mode == "null-events":
            activation["events"] = None
        if mode == "no-events":
            del activation["events"]
        if mode == "completion-disabled":
            metadata.update(arguments=False, completions=[["left", "right"]])
        if mode == "completion-blank":
            metadata.update(completions=[["ok", ""]])
        if mode == "completion-space":
            metadata.update(completions=[["two words"]])
        if mode == "bad-scope":
            metadata.update(scope="plugin")
        if mode == "bad-alias":
            metadata.update(aliases=["a", 1])
        if mode == "bad-event-type":
            activation["events"] = [{"event": "file:saved"}]
        if mode == "bad-command-type":
            activation["commands"] = [{"name": 1}]
        if mode == "command-tuple":
            activation["commands"] = [[command, metadata]]
        if mode == "activation-tuple":
            activation = [1, [cmd], []]
        if mode == "partial-activation-tuple":
            activation = [1, [cmd]]
        if mode == "meta-tuple":
            cmd["metadata"] = ["Launch", "Test", None, [], True, "editor", True]
        if mode == "scope-map":
            metadata["scope"] = {"editor": None}
        if mode == "active-no-args":
            metadata["arguments"] = False
        if mode == "active-error":
            metadata["arguments"] = True
        if mode == "missing-version":
            del activation["protocol_version"]
        if mode == "error":
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": -32001, "message": "not configured"},
                    }
                ),
                flush=True,
            )
            continue
        if mode == "valid-meta":
            metadata.update(
                aliases=["first", "second"],
                category="Tools",
                title="Pick",
                scope="global",
                visible=False,
                completions=[["ok", "go"]],
            )
        result(message, activation)
    elif kind == "command/execute":
        record([kind, message["params"]])
        if mode == "busy" and message["params"]["raw_args"] == "hold":
            wait()
        if mode == "active-error" and message["params"]["raw_args"] == "denied":
            print(
                json.dumps(
                    {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32001, "message": "not allowed"}}
                ),
                flush=True,
            )
        else:
            result(message, {"message": "Command complete"})
    elif kind == "event/notify":
        record([kind, message["params"]])
    elif kind == "shutdown":
        result(message, None)
    elif kind == "exit":
        break
    elif kind:
        record([kind, message["params"]])
