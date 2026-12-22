#!/usr/bin/env python3
"""Extract the editor tool contracts from the pinned Red using a local stdio fixture."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/parity"))
from conversation import messages, setup, terminal, wait
from git_generation import run as generate_commit
from inventory import EDITOR_UPDATE


def capture(red, native):
    with terminal(red, True, setup=setup(native)) as (root, view, send, _):
        send(":AgentStart")
        send("Enter")
        if native:
            wait(view, "Trust this workspace?", "Trust workspace", "$PROJECT")
            assert not messages(root, "thread/start")
            time.sleep(0.42)
            send("Right")
            send("Enter")
        wait(view, "Agent session started")
        request, = messages(root, "thread/start")
        assert not messages(root, "turn/start")
        assert request["cwd"] == str(root)
        return request


def export(checkout, check):
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    if sha != EDITOR_UPDATE:
        raise SystemExit(f"Expected the pinned Red checkout at {EDITOR_UPDATE}")
    exe = checkout / "target/release/red"
    editor = capture(exe, False)
    native = capture(exe, True)
    tools = editor["dynamicTools"]
    assert tools == native["dynamicTools"]
    assert len(tools) == len({tool["name"] for tool in tools}) > 0
    assert all(tool["type"] == "function" and isinstance(tool["inputSchema"], dict) for tool in tools)
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-contract-") as tmp:
        _, wire, _ = generate_commit(exe, True, Path(tmp).resolve() / "home", "legacy")
        commit, = [msg["params"] for msg in wire if msg.get("method") == "thread/start"]
    # Capture only the static provider instructions and the tool schema.
    # Workspace-specific configuration and request IDs stay in the fixture.
    instructions = {
        "baseInstructions": editor["baseInstructions"],
        "commitInstructions": commit["baseInstructions"],
        "developerInstructions": native["developerInstructions"],
    }
    assert all(text and request["cwd"] not in text for text in instructions.values()
               for request in (editor, native, commit))
    assets = {"agent-tools.json": tools, "agent-instructions.json": instructions}
    for name, payload in assets.items():
        output = ROOT / "runtime" / name
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if check:
            if output.read_text() != text:
                raise SystemExit(f"{name} differs from the pinned Red")
        else:
            output.write_text(text)
    print(f"Verified {len(tools)} editor tools and three Codex instructions at {sha[:8]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    export(args.checkout.resolve(), args.check)
