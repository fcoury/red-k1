"""Check Red's Agent against a second, independent local language server."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_tools import BINARY, messages, prepare, replies, terminal, wait
from agent_language_test import EXTRA, SOURCE, events, invalid_options, queries, setup_server


CASES = ("push", "pull", "mixed", "workspace", "page", "timeout", "stale", "undo", "redo",
         "above", "intersect", "hidden", "offline")


def enter_source(root, case, view, send):
    send(":edit main.rs")
    send("Enter")
    wait(view, "fn demo")
    deadline = time.monotonic() + 6
    while not events(root, "textDocument/didOpen"):
        if time.monotonic() >= deadline:
            raise AssertionError(("language server never opened main.rs", view()))
        time.sleep(0.02)
    if case not in ("pull", "timeout"):
        wait(view, "first note")
    if case in ("stale", "undo", "redo", "above", "intersect"):
        send({"above": "Oabove", "intersect": "4liQ"}.get(case, "iλ"))
        send("Escape")
        wait(view, "NORMAL", {"above": "above", "intersect": "dQemo"}.get(case, "λfn"))
        if case in ("undo", "redo"):
            send("u")
            wait(view, "NORMAL", "fn demo", absent=("λfn",))
            if case == "redo":
                send("C-r")
                wait(view, "NORMAL", "λfn")


def normalize(data, root, started):
    # Receipt time is local to each process. Keep nulls, check the range
    # of every real timestamp and compare all reported document revisions.
    for row in data:
        for doc in row["result"]["contentItems"][0]["text"].get("documents", []):
            stamp = doc["received_at_ms"]
            if stamp is not None:
                assert started <= stamp <= time.time_ns() // 1_000_000, stamp
                doc["received_at_ms"] = "$RECEIVED"
    return json.loads(json.dumps(data, ensure_ascii=False).replace(str(root), "$PROJECT"))


def trial(exe, reference, case):
    def setup(root, helper, cfg):
        prepare(root, helper, cfg)
        if case != "offline":
            setup_server(root, cfg, case)

    started = time.time_ns() // 1_000_000
    with terminal(exe, reference, setup=setup) as (root, view, send, _):
        if case != "offline":
            enter_source(root, case, view, send)
        calls = invalid_options() if case == "offline" else queries(case)
        (root / "tool-calls.json").write_text(json.dumps(calls))
        send(" A")
        wait(view, "Agent prompt")
        send("local tools")
        send("Enter")
        frame = wait(view, "Worked for", "Fixture answer 1.", "Ask a follow-up",
                     absent=("agent working", "Thinking…", "Writing…", "Working…"))
        data = replies(root)
        assert len(data) == len(calls)
        # A hidden refresh may load one more buffer. A status check alone
        # must never trigger a server or add a buffer to the editor.
        opened = events(root, "textDocument/didOpen")
        assert len(opened) == {"offline": 0, "hidden": 2}.get(case, 1)
        if opened:
            assert opened[0]["textDocument"]["text"] == SOURCE
            assert (root / "main.rs").read_text() == SOURCE
            assert (root / "extra.rs").read_text() == EXTRA
        pulls = events(root, "textDocument/diagnostic")
        assert len(pulls) == int(case in ("pull", "mixed"))
        start, = messages(root, "thread/start")
        all_tools = {spec["name"]: spec for spec in start["dynamicTools"]}
        schemas = {name: all_tools[name] for name in ("lsp_status", "lsp_diagnostics")}
        return normalize(data, root, started), frame, schemas


def compare(red, cases):
    total = matched = frames = 0
    for case in cases:
        expected, left, contracts = trial(red, True, case)
        actual, right, tools = trial(BINARY, False, case)
        assert contracts == tools
        if left == right:
            frames += 1
        else:
            print(case, "cursor", left[1], right[1])
            for i, (a, b) in enumerate(zip(left[0], right[0], strict=True)):
                if a != b:
                    print(f"row {i} Red {a!r}\n       K1 {b!r}")
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if a == b:
                matched += 1
            else:
                print(case, i, "Red", str(a)[:2300], "\nK1", str(b)[:2300])
        print(case, len(actual), "replies", flush=True)
    print(f"{matched}/{total} replies and {frames}/{len(cases)} screens matched.")
    if total != matched or frames != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    opts = parser.parse_args()
    compare(opts.red.resolve(), opts.cases or CASES)
