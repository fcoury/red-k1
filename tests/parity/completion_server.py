"""Drive buffer and language-server completion through the same isolated fixture."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import difference, menu_grid
from welcome import BINARY, first_launch

SERVER = Path(__file__).resolve().parents[1] / "lsp_server.py"
CASES = [
    ("merge", "FelixBase\n", ["o", "F", "reply", "\x1b[B", "\t", "\x1b", "save", "u", "save"]),
    ("rebase", "Glass Glasses\n👋  tail\n", ["jlaG", "l", "reply", "\x1b[B", "\x1b[A", "\t", "\x1b", "save", "u", "save"]),
    ("manual", "Fellow Ferry\n", ["oF", "\x1b[B", "reply", "\t", "\x1b", "save"]),
    ("dismiss", "Fellow\n", ["oF", "\x05", "reply", "!", "\x1b", "save"]),
    ("commit", "obj", ["A.", "reply", "\x05", "Z", "reply", ";", "\x1b", "save", "u", "save"]),
]


def run(exe, reference, case):
    name, content, steps = case
    args = [str(SERVER), "--mode", "incremental", "--state", "server.json",
            "--completion", "--release", "go"]
    opts = [
        "lsp.enabled=true",
        f"lsp.servers.rust.command={json.dumps(sys.executable)}",
        f"lsp.servers.rust.args={json.dumps(args)}",
    ]
    with first_launch(exe, reference, name=name + ".rs", content=content, options=opts) as (ed, _):
        root = Path(ed.env["HOME"])
        state = root / "server.json"
        release = root / "go"

        def status():
            return json.loads(state.read_text()) if state.exists() else {}

        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        ed.wait(lambda: status().get("opened"))
        frames, files, requests = [], [], []
        for step in steps:
            if step == "reply":
                target = len(requests) + 1
                ed.wait(lambda: status().get("completion_requests", 0) >= target)
                info = status()
                requests.append((info["position"], info["context"]))
                release.touch()
                ed.wait(lambda: status().get("answered", 0) >= target)
                release.unlink()
                # The server writing to a pipe and the user seeing a selectable
                # item are separate events. Compare both sides of the update.
                if name == "dismiss":
                    deadline = time.monotonic() + 0.4
                    while time.monotonic() < deadline:
                        ed.pump()
                    assert "FelixCandidate" not in ed.screen
                else:
                    marker = "Globe()" if name == "rebase" else "FelixCandidate"
                    if name == "commit" and target == 2:
                        marker = "Zebra"
                    ed.wait(lambda: marker in ed.screen, timeout=1.5)
                frames.append((step, menu_grid(ed)))
                continue
            if step == "save":
                dest = root / f"written-{len(files)}.txt"
                ed.send(f":w! {dest.name}\r", frame=False)
                ed.wait(lambda: dest.exists() and dest.stat().st_size)
                files.append(dest.read_bytes())
                continue
            ed.send(step, frame=False)
            stop = time.monotonic() + 0.2
            while time.monotonic() < stop:
                ed.pump()
            frames.append((step, menu_grid(ed)))
        return frames, files, requests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    passed = total = writes = count = 0
    for case in CASES:
        red, saved, requests = run(args.red.resolve(), True, case)
        k1, actual, sent = run(BINARY, False, case)
        assert saved == actual, (case[0], saved, actual)
        assert requests == sent, (case[0], requests, sent)
        writes += len(saved)
        count += len(requests)
        for (step, old), (_, new) in zip(red, k1, strict=True):
            total += 1
            diff = difference(old, new)
            if diff:
                print(f"{case[0]} {step!r} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} server completion screens matched. "
          f"Matched {writes} saved files and {count} requests.")
    if total != passed:
        raise SystemExit(1)
