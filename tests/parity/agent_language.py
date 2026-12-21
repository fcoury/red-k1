"""Check Red's Agent against a second, independent local language server."""

import argparse
import json
from pathlib import Path
import sys
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_tools import BINARY, messages, prepare, replies, terminal, wait
from agent_language_test import EXTRA, RENAMES, SOURCE, events, invalid_options, queries, rename_calls, setup_server
from agent_writes import normalize_time


CASES = ("push", "pull", "mixed", "workspace", "page", "timeout", "stale", "undo", "redo",
         "above", "intersect", "hidden", "offline", *RENAMES)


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
    plans = set()
    for row in data:
        payload = row["result"]["contentItems"][0]["text"]
        if "plan_id" in payload:
            key = payload["plan_id"]
            assert UUID(key).version == 4 and key not in plans
            plans.add(key)
            assert not payload["applied"] and not payload["saved"]
            payload["plan_id"] = f"$PLAN{len(plans)}"
        for doc in payload.get("documents", []):
            stamp = doc["received_at_ms"]
            if stamp is not None:
                assert started <= stamp <= time.time_ns() // 1_000_000, stamp
                doc["received_at_ms"] = "$RECEIVED"
    return json.loads(json.dumps(data, ensure_ascii=False).replace(str(root), "$PROJECT"))


def rename_events(root):
    # IDs belong to each server connection. Compare the ordered methods,
    # versions, UTF-16 ranges and content changes the server actually sees.
    result = []
    for line in (root / "language-log").read_bytes().split(b"\n")[:-1]:
        packet = json.loads(line)
        method = packet.get("method", "")
        if method.startswith("textDocument/"):
            result.append([method, packet.get("params")])
    return json.loads(json.dumps(result).replace(str(root), "$PROJECT"))


def trial(exe, reference, case):
    def setup(root, helper, cfg):
        prepare(root, helper, cfg)
        if case != "offline":
            setup_server(root, cfg, case)

    started = time.time_ns() // 1_000_000
    with terminal(exe, reference, setup=setup) as (root, view, send, _):
        if case != "offline":
            enter_source(root, case, view, send)
        if case in RENAMES:
            calls = rename_calls(case)
        else:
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
        expected_opens = 2 if case in ("hidden", "active", "opened", "superseded") else 1
        assert len(opened) == (0 if case == "offline" else expected_opens)
        if opened:
            assert opened[0]["textDocument"]["text"] == SOURCE
            assert (root / "main.rs").read_text() == SOURCE
            assert (root / "extra.rs").read_text() == ("external writer\n" if case == "disk" else EXTRA)
            assert not (root / "brand.txt").exists()
        pulls = events(root, "textDocument/diagnostic")
        assert len(pulls) == int(case in ("pull", "mixed"))
        start, = messages(root, "thread/start")
        all_tools = {spec["name"]: spec for spec in start["dynamicTools"]}
        schemas = {name: all_tools[name] for name in (
            "lsp_status", "lsp_diagnostics", "lsp_prepare_rename", "lsp_preview_rename", "lsp_apply_edit",
        )}
        wire = rename_events(root) if case in RENAMES else []
        grid = [normalize_time(line) for line in frame[0]], frame[1]
        return normalize(data, root, started), grid, schemas, wire


def compare(red, cases):
    total = matched = frames = requests = 0
    for case in cases:
        expected, left, contracts, sent = trial(red, True, case)
        actual, right, tools, received = trial(BINARY, False, case)
        assert contracts == tools
        assert sent == received, (case, sent, received)
        requests += len(sent)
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
    print(f"{matched}/{total} replies and {frames}/{len(cases)} screens matched, {requests} rename protocol messages.")
    if total != matched or frames != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    opts = parser.parse_args()
    compare(opts.red.resolve(), opts.cases or CASES)
