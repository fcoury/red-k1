"""Compare the text shown for editor-tool notifications from a local provider."""

import argparse
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_native import normalize
from conversation import BINARY, messages, setup, terminal, wait
from agent_tool_activity_test import operations, tool_events


CASES = ("read", "services", "writes", "errors")


def trial(exe, reference, case, native, dimensions):
    frames = []

    def prepare(root, helper, cfg):
        setup(native)(root, helper, cfg)
        prefs = cfg / "preferences.json"
        prefs.write_text(json.dumps({**json.loads(prefs.read_text()), "native_codex_workspaces": [str(root)]}))
        (root / "server-events.json").write_text(json.dumps(tool_events(case, root)))

    with terminal(exe, reference, setup=prepare) as (root, view, send, _):
        def capture(*labels):
            lines, caret = wait(view, *labels, absent=("agent working", "Working…", "Thinking…", "Writing…"))
            assert not any("EXCLUDED FILE CONTENT" in line for line in lines)
            frames.append(([normalize(row) for row in lines], caret))

        def click(label):
            lines, _ = view()
            row = next(i for i, text in enumerate(lines) if label in text)
            where = f"9;{row + 1}"
            send(f"\x1b[<0;{where}M\x1b[<0;{where}m")

        operations_in_turn = operations(case, root)
        send(dimensions)
        wait(view, "NORMAL")
        send(" A")
        wait(view, "Agent prompt")
        send("test activity")
        send("Enter")
        capture(f"▸ Activity · {len(operations_in_turn)} actions", "Worked for", "Fixture answer 1.")
        click("▸ Activity")
        capture("View all details…")
        click("View all details")
        for index in range(len(operations_in_turn)):
            if index:
                send("j")
            # Each duration or failure label identifies the selected detail.
            detail = {
                ("writes", 5): "no", ("writes", 6): "stale revision",
                ("errors", 0): "file not found", ("errors", 2): "Tool failed",
                ("errors", 5): "invalid argument",
            }.get((case, index), f"{12 + index} ms")
            capture("Agent activity", "Diff · wrap", "│ " + detail)
            assert frames[-1][0][index + 3].startswith("›")
        send("q")
        capture("View all details…", "Fixture answer 1.")
        start, = messages(root, "thread/start")
        assert {spec["name"] for spec in start["dynamicTools"]} >= {op["tool"] for op, _ in operations_in_turn}
        assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
        assert not (root / "file").exists() and not (root / "new").exists()
        return frames


def compare(red, cases):
    count = failed = 0
    for native in (False, True):
        for dimensions, case in product([(96, 26), (176, 45)], cases):
            expected = trial(red, True, case, native, dimensions)
            actual = trial(BINARY, False, case, native, dimensions)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if a == b:
                    continue
                failed += 1
                print(native, case, i, "caret", a[1], b[1])
                for y, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                    if old != new:
                        print(f"row {y} Red {old!r}\n       K1 {new!r}")
            print(native, dimensions, case, len(expected), "frames")
    print(f"{count - failed}/{count} editor-tool activity frames matched")
    if failed or not count:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
