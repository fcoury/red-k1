"""Check RPC clipboard effects with an in-memory session client. No system clipboard is used."""

import argparse
import json
from pathlib import Path
import socket
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_clipboard import BINARY, OFFLINE, input_event, owner, read, send
from rpc_status import ALPHA, install

TEXT = "result 👋\n"
LIMIT = 1024 * 1024
DENIED = {"startup", "file-event", "after-result", "new-input", "repeat", "panel-repeat"}
CASES = {
    **{name: {"text": TEXT} for name in (
        "command", "mapped", "lazy", "numeric", "panel-key", "panel-click", "disabled", "startup",
        "file-event", "after-result", "new-input", "repeat", "panel-repeat", "disconnect",
    )},
    "empty": {"text": ""},
    "chunk": {"text": "x" * 131071 + "🌊\x00z"},
    "limit": {"text": "🌊" * (LIMIT // 4)},
    "large": {"text": "x" * (LIMIT + 1)},
    "missing": {},
    "unknown": {"text": "value", "owner": "other"},
    "wrong": {"text": 72},
    "null": None,
}


class Client:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.copies = []
        self.chunks = []
        self.sequence = 0
        self.rows = {}
        self.connect()

    def connect(self):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(12)
            sock.connect(str(self.endpoint / "clip.sock"))
            self.stream = sock.makefile("rwb")
        token = (self.endpoint / "clip.token").read_text()
        send(self.stream, dict(type="connect", columns=96, rows=20, protocol_version=5,
                               reconnect_token=token, last_revision=None, focused=True))
        hello = read(self.stream)
        assert hello["type"] == "connected"
        self.rows = {row["row"]: row["text"] for row in hello["render"]["lines"]}

    def exchange(self, msg):
        send(self.stream, msg)
        while True:
            response = read(self.stream)
            if response["type"] == "clipboard_write":
                data = response["text"]
                assert len(data.encode()) <= 128 * 1024
                self.chunks.append(data)
                if response["final_chunk"]:
                    self.copies.append("".join(self.chunks))
                    self.chunks.clear()
                continue
            assert response["type"] == "render", response["type"]
            self.rows.update({row["row"]: row["text"] for row in response["delta"]["lines"]})
            if response["sequence"] == msg.get("sequence", 0):
                return

    def keys(self, text):
        for key in text:
            self.sequence += 1
            self.exchange(input_event(key, self.sequence, "legacy"))

    def click(self, x):
        for action in ("Down", "Up"):
            self.sequence += 1
            event = dict(kind={action: "Left"}, row=0, column=x, modifiers="")
            self.exchange(dict(type="input", sequence=self.sequence, event=dict(kind="mouse", event=event)))

    def wait(self, path):
        deadline = time.monotonic() + 12
        while not path.exists():
            self.exchange({"type": "heartbeat"})
            if time.monotonic() >= deadline:
                raise TimeoutError((path.name, self.rows.get(19)))
            time.sleep(0.02)
        self.exchange({"type": "heartbeat"})
        return json.loads(path.read_bytes())

    def close(self, action):
        send(self.stream, {"type": action})
        assert read(self.stream)["type"] == ("stopped" if action == "stop" else "detached")
        self.stream.close()


def run(exe, reference, root, name):
    root.mkdir()
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"),
               XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"),
               PATH="/usr/bin:/bin", TERM="xterm-256color")
    cfg = root / ("config/red" if reference else "config/red-k1")
    endpoint = cfg / "run" if reference else root / "state/red-k1/run"
    cfg.mkdir(parents=True)
    (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"0.16.3"}\n')
    doc = root / "demo.txt"
    doc.write_text("unchanged\n")
    events = [] if name == "lazy" else ["editor:ready"]
    if name == "file-event":
        events.append("file:saved")
    install(exe, root, env, [name, CASES[name], events], fixture="rpc_copy_fixture.py", events=events)
    flags = [f for f in OFFLINE if not f.startswith("clipboard.")] + [
        "clipboard.backend=osc52", f"clipboard.enabled={str(name != 'disabled').lower()}", "key_hints.enabled=false",
    ]
    if name == "mapped":
        flags.append('keys.normal.x={PluginCommand="AlphaStatus"}')
    args = [arg for flag in flags for arg in ("-c", flag)]
    with owner(exe, root, env, "clip", endpoint, *args):
        session = Client(endpoint)
        if events:
            session.wait(root / "ready.json")
        if name != "startup":
            session.keys({"mapped": "x", "file-event": ":w\r"}.get(name, f":{ALPHA}\r"))
        if name.startswith("panel"):
            session.wait(root / "focused.json")
            if name == "panel-click":
                session.click(session.rows[0].index("Copy"))
            else:
                session.keys("x")
            assert session.wait(root / "button.json") == {"id": "result", "action": "copy"}
        if name in ("new-input", "disconnect"):
            session.wait(root / "waiting.json")
            if name == "disconnect":
                session.close("detach")
                session.connect()
            else:
                session.keys("l")
            (root / "continue").touch()
        if name in ("repeat", "panel-repeat"):
            assert session.wait(root / "first.json") == {"jsonrpc": "2.0", "id": "copy", "result": None}
            assert session.copies == [TEXT]
            (root / "continue").touch()
        answer = session.wait(root / "answer.json")
        assert "red/ClipboardWrite" in session.wait(root / "methods.json")
        assert not session.chunks
        session.close("stop")
    assert doc.read_bytes() == b"unchanged\n"
    return answer, session.copies


def compare(red, names):
    matched = rejected = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-copy-", dir="/tmp") as folder:
            root = Path(folder).resolve()
            if name != "disconnect":
                expected, sent = run(red, True, root / "original", name)
            actual, copies = run(BINARY, False, root / "port", name)
            assert actual["jsonrpc"] == "2.0"
            if name in DENIED or name == "disconnect":
                if name != "disconnect":
                    assert expected["result"] is None
                    assert sent == [TEXT] * (2 if name in ("repeat", "panel-repeat") else 1), name
                assert actual["id"] == ("second" if name in ("repeat", "panel-repeat") else "copy")
                assert actual["error"]["code"] == -32004 and "action" in actual["error"]["message"], (name, actual)
                assert copies == ([TEXT] if name in ("repeat", "panel-repeat") else []), name
                rejected += 1
            else:
                assert actual == expected, (name, expected, actual)
                if "error" in expected:
                    assert expected["error"]["code"] == (-32004 if name == "disabled" else -32602)
                    assert not sent and not copies
                else:
                    assert sent == copies == [CASES[name]["text"]], name
                matched += 1
    print(f"{matched} matching clipboard replies and transfers, {rejected} blocked writes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
