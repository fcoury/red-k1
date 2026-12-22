"""Compare RPC plugin startup, negotiation, delayed events and command arguments."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, settle
from rpc_status import ALPHA, install
from welcome import first_launch

READY, OPENED, SAVED = "editor:ready", "file:opened", "file:saved"
START = f":{ALPHA} run now\r"
OPEN = ":e other.txt\r"
SAVE = ":w\r"

CASES = {
    "methods": ([], [START]),
    "command": ([], [START, f":{ALPHA} next\r"]),
    "args": ([], [f':{ALPHA}  two   args "a b"  中\u2003space\r']),
    "no-args": ([], [START, f":{ALPHA}\r"]),
    "no-metadata": ([], [START]),
    "no-events": ([], [START]),
    "ready": ([READY], [START]),
    "saved": ([SAVED], [SAVE, START, SAVE]),
    "opened": ([OPENED], [OPEN, SAVE, START]),
    "all": ([READY, OPENED, SAVED], [OPEN, SAVE, START]),
    "pending": ([SAVED, OPENED], [SAVE, OPEN, SAVE, "release", START]),
    "pending-command": ([SAVED], [START, SAVE, SAVE, "release", START]),
    "command-first": ([], [START, START, "release", START]),
    "event-first": ([SAVED], [SAVE, START, "release", START]),
    "ready-first": ([READY], [START, "release", START]),
    "extra-event": ([], [START, SAVE]),
    "missing-events": ([SAVED], [SAVE, START]),
    "duplicate-event": ([SAVED], [SAVE, START]),
    "bad-manifest": (["buffer:changed"], [START]),
    "double-manifest": ([SAVED, SAVED], [SAVE, START]),
    "busy": ([], [f":{ALPHA} hold\r", START, "release", START]),
    "ready-order": ([SAVED, READY, OPENED], [OPEN, SAVE, "release", START]),
    "command-event-order": ([SAVED, OPENED], [START, OPEN, SAVE, "release", START]),
    "valid-meta": ([], [START, f":{ALPHA} ok\r"]),
    "active-no-args": ([], [f":{ALPHA}\r", START, f":{ALPHA}\r"]),
    "active-error": ([], [f":{ALPHA} denied\r", START]),
    "activation-tuple": ([], [START]),
    "partial-activation-tuple": ([], [START]),
    "meta-tuple": ([], [START]),
    "scope-map": ([], [START]),
    "many-files": ([OPENED, SAVED], [OPEN, SAVE, ":edit third.txt\r", ":file third.txt\r", START]),
}
for name in (
    "bad-version",
    "wrong-type",
    "unknown-key",
    "unknown-field",
    "missing-command",
    "duplicate",
    "renamed",
    "unknown-meta",
    "bad-title",
    "bad-arguments",
    "bad-completions",
    "null-events",
    "bad-event-type",
    "bad-command-type",
    "command-tuple",
    "missing-version",
    "error",
    "completion-disabled",
    "completion-blank",
    "completion-space",
    "bad-scope",
    "bad-alias",
):
    CASES[name] = ([], [START, START])


def records(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def run(exe, reference, root, name):
    events, steps = CASES[name]

    def prepare(folder, env):
        (folder / "other.txt").write_text("second\n")
        (folder / "third.txt").write_text("third\n")
        control = {"case": name, "events": events, "gated": "release" in steps and name != "busy"}
        install(exe, folder, env, control, fixture="rpc_activation_fixture.py", events=events)

    trace = root / "calls.jsonl"
    history = []
    with first_launch(exe, reference, home=root, prepare=prepare) as (ed, _):
        ed.send("q", frame=False)
        ed.sees("NORMAL")
        settle(ed, 0.25)
        for step in [None, *steps]:
            if step == "release":
                (root / "release").touch()
            elif step:
                ed.send(step, frame=False)
            if step:
                settle(ed, 0.25)
            history.append((len(records(trace)), ed.lines[ed.rows].strip()))
        assert (root / "other.txt").read_text() == "second\n"
        if "needs attention" in ed.lines[ed.rows]:
            ed.send(":messages\r", frame=False)
            ed.sees("Messages ·")
            settle(ed, 0.1)
            history.append(
                [
                    line.split("│")[2].strip()
                    for line in ed.screen.splitlines()
                    if line.count("│") >= 3
                    and line.split("│")[2].strip().startswith(("Stage:", "RPC ", "invalid RPC"))
                ]
            )
    return records(trace), history


def compare(red, names, show):
    failures = 0
    total = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-activate-", dir="/tmp") as folder:
            home = Path(folder).resolve() / "home"
            before = run(red, True, home, name)
            home.rename(home.with_name("reference"))
            after = run(BINARY, False, home, name)
            total += len(before[0])
            if show or before != after:
                print(name, "Rust", *before)
                print(name, "K1", *after)
            failures += before != after
    print(f"{len(names)-failures}/{len(names)} activation histories matched, {total} recorded messages.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
