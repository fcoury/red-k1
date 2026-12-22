"""Local clipboard protocol fixture. Uses only synthetic text and JSON on pipes."""

import json
from pathlib import Path
import sys
import time

root = Path(Path(__file__).with_name("fixture-root").read_text())
command = sys.argv[1]
case, payload, events = json.loads((root / "statusline-cases.json").read_bytes())


def save(name, value):
    temp = root / (name + ".tmp")
    temp.write_text(json.dumps(value))
    temp.rename(temp.with_suffix(".json"))


def send(**fields):
    print(json.dumps({"jsonrpc": "2.0", **fields}, ensure_ascii=False, separators=(",", ":")), flush=True)


def release():
    deadline = time.monotonic() + 10
    while not (root / "continue").exists():
        if time.monotonic() > deadline:
            raise TimeoutError(case)
        time.sleep(0.01)


def write(token):
    send(id=token, method="red/ClipboardWrite", params=payload)


for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    key = msg.get("id")
    if method == "initialize":
        save("methods", msg["params"]["host_methods"])
        send(id=key, result={"protocol_version": 1, "commands": [{"name": command}], "events": events})
    elif method == "event/notify":
        if msg["params"]["name"] == "editor:ready":
            save("ready", True)
            if case == "startup":
                write("copy")
        elif msg["params"]["name"] == "file:saved":
            write("copy")
    elif method == "command/execute":
        pending = key
        if case.startswith("panel"):
            action = {"id": "copy", "label": "Copy", "key": "x"}
            send(id="panel", method="red/TextPanelCreate",
                 params={"id": "result", "title": "Result", "side": "right", "width": 40, "actions": [action]})
        else:
            if case == "after-result":
                send(id=pending, result={})
            if case in ("new-input", "disconnect"):
                save("waiting", True)
                release()
            write(23 if case == "numeric" else "copy")
    elif method == "panel/event":
        save("button", msg["params"])
        write("copy")
    elif method == "shutdown":
        send(id=key, result=None)
    elif method == "exit":
        break
    elif key == "panel":
        assert msg["result"] is None
        send(id="focus", method="red/TextPanelFocus", params={"id": "result"})
    elif key == "focus":
        assert msg["result"] is None
        send(id=pending, result={})
        save("focused", True)
    elif key in ("copy", 23, "second"):
        if key != "second" and case in ("repeat", "panel-repeat"):
            save("first", msg)
            release()
            write("second")
        else:
            save("answer", msg)
            if case not in ("startup", "file-event", "after-result") and not case.startswith("panel"):
                send(id=pending, result={})
