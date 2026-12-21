"""Lose a PTY during an inline request and a filter, then reattach to the same owner.

The default run is local. A disposable loopback OpenSSH host can supply the
three commands as a transport. No SSH account configuration is read here.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
from terminal_test import BINARY, Editor, existing_user

SESSION = "ssh-check"
INITIAL = "first\nsecond\n"
ESC = "\x1b"


def local_command(action):
    if action == "start":
        return [BINARY, f"--detach={SESSION}", "notes.txt"]
    return [BINARY, "--attach" if action == "attach" else "--stop", SESSION]


def eventually(predicate, description, timeout=15):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"Timeout waiting for {description}")


def exited(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def interrupt(client):
    # Close the transport in raw mode without sending Red's detach shortcut.
    assert client.proc.poll() is None
    client.proc.kill()
    client.proc.wait(timeout=8)


def interrupt_filter(root, client):
    (root / "filter.sh").write_text(
        "set -eu\ntouch filter.ready\n"
        "while [ ! -f filter.go ]; do sleep 0.1; done\n"
        "tr a-z A-Z\ntouch filter.done\n"
    )
    try:
        client.send(":%!sh filter.sh\r")
        client.sees("Shell running")
        client.wait((root / "filter.ready").exists, timeout=10)
        interrupt(client)
    finally:
        (root / "filter.go").touch()
    eventually((root / "filter.done").exists, "filter output without a client")


def run(root, command=local_command):
    if any(root.iterdir()):
        raise ValueError("The reconnect test requires an empty temporary home")
    existing_user(root)
    source = root / "notes.txt"
    source.write_text(INITIAL)
    provider = root / "provider"
    shutil.copyfile(TESTS / "agent_fixture.py", provider)
    provider.chmod(0o700)
    settings = root / "config/red-k1/config.toml"
    settings.write_text(
        "fetch_release_notes=false\nshow_whats_new=false\ninline_context_preview=true\n"
        "[lsp]\nenabled=false\n[updates]\nmode='off'\n[clipboard]\nenabled=false\n"
        f"[agent]\nbackend='codex'\ncommand={json.dumps(str(provider))}\n"
    )
    env = dict(
        HOME=str(root), XDG_CONFIG_HOME=str(root / "config"),
        XDG_STATE_HOME=str(root / "state"), PATH="/usr/bin:/bin",
        TERM="xterm-256color", COLORTERM="truecolor", LANG="C.UTF-8",
    )
    endpoint = root / "state/red-k1/run"
    owner = endpoint / f"{SESSION}.pid"
    clients = []

    def connect(action):
        exe, *args = command(action)
        client = Editor(root, args, env, binary=exe)
        clients.append(client)
        return client

    def check_owner():
        assert source.read_text() == INITIAL
        assert owner.read_text() == pid
        os.kill(int(pid), 0)

    def history(client, name):
        client.send(f":InlineHistoryExport {name}.json\r", frame=False)
        client.wait(lambda: f"exported inline history to {name}.json" in client.screen, timeout=12)
        target = root / (name + ".json")
        return json.loads(target.read_text())["conversations"][0]["turns"][0]

    try:
        first = connect("start")
        first.wait(lambda: "NORMAL" in first.screen, timeout=20)
        pid = owner.read_text()
        first.send("idraft ")
        first.sees("draft first")
        first.send(ESC)
        first.sees("NORMAL")
        first.send("j iwait for reconnect\x13")
        first.wait(lambda: (root / "provider.pid").exists(), timeout=15)
        agent = (root / "provider.pid").read_text()
        interrupt(first)
        check_owner()
        os.kill(int(agent), 0)
        (root / "release").touch()
        eventually((root / "provider.sent").exists, "provider output without a client")
        assert (root / "provider.sent").read_text() == agent
        # Verify the owner finished the turn before attaching a new client.
        # Reconnection below must recover the actual proposed replacement.
        eventually(lambda: exited(int(agent)), "provider exit after the reply")
        check_owner()
        print("Provider finished under the original owner after transport loss", flush=True)

        again = connect("attach")
        again.wait(lambda: "PROPOSED" in again.screen, timeout=20)
        assert owner.read_text() == pid and source.read_text() == INITIAL
        again.send("a")
        again.sees("Applied without saving")
        again.sees("draft first")
        again.sees("Edited")
        kept = history(again, "kept")
        assert kept["session_id"] == "test" and kept["transaction_id"], kept
        assert kept["before"] == "second" and kept["prompt"] == "wait for reconnect"
        assert kept["disposition"] == "kept"
        again.send("ggA later")
        again.sees("draft first later")
        again.send(ESC)
        again.sees("NORMAL")
        again.send(":AgentHistory\r")
        again.wait(lambda: "3 edits" in again.screen, timeout=15)
        again.send("j")
        again.send("r", frame=False)
        again.wait(lambda: "4 edits" in again.screen, timeout=12)
        again.send("q")
        again.sees("draft first later")
        again.sees("second")
        again.send("u")
        again.sees("Edited")
        restored = history(again, "restored")
        for key in ("session_id", "request_id", "transaction_id"):
            assert restored[key] == kept[key], key
        again.send(":SessionSave after-loss\r")
        again.sees("Saved workspace")
        workspace = json.loads((endpoint.parent / "workspace-after-loss.json").read_text())
        nodes = workspace["buffers"][0]["undo_history"]["nodes"]
        edits = [node["transaction"] for node in nodes]
        tx = next(edit for edit in edits if edit["id"] == kept["transaction_id"])
        assert tx["origin"] == {
            "kind": "agent", "session_id": kept["session_id"], "turn_id": kept["request_id"],
        }, tx
        assert edits[0]["origin"] == edits[2]["origin"] == {"kind": "user"}
        print("Selective revert and undo kept the later human edit and the original IDs", flush=True)

        assert b"Stopped agent" not in again.raw
        interrupt_filter(root, again)
        check_owner()
        final = connect("attach")
        final.wait(lambda: "Filter applied" in final.screen, timeout=20)
        final.send(ESC)
        final.wait(lambda: "Jobs · all" not in final.screen)
        final.sees("DRAFT FIRST LATER")
        final.sees("EDITED")
        final.send("u")
        final.sees("draft first later")
        final.sees("Edited")
        final.send("\x12")
        final.sees("DRAFT FIRST LATER")
        final.sees("EDITED")
        assert owner.read_text() == pid and source.read_text() == INITIAL
        final.send(":w\r", frame=False)
        final.wait(lambda: source.read_bytes() == b"DRAFT FIRST LATER\nEDITED\n", timeout=10)
        final.send("\x1c", frame=False)
        final.wait(lambda: final.proc.poll() is not None, timeout=10)
        assert final.proc.returncode == 0
        print("Filter survived a second disconnect and only the explicit write changed disk", flush=True)
    finally:
        (root / "release").touch()
        for client in clients:
            client.close()
        if owner.is_file():
            subprocess.run(command("stop"), env=env, cwd=root, timeout=12, check=True)
    eventually(lambda: not any((endpoint / f"{SESSION}.{ext}").exists()
                               for ext in ("pid", "sock", "token")), "session cleanup")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="rk-drop-", dir="/tmp") as tmp:
        run(Path(tmp).resolve())
    print("Two abrupt local PTY disconnects passed")
