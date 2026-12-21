"""Follow Agent notes through the terminal, the chooser and real editor edits."""

import argparse
import json
from pathlib import Path
import sys
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_tools import BINARY, prepare, replies, request, terminal, wait
from agent_tools_test import notes, overlapping


EDIT = ["Tab", "q", "]i", "[i", " ]c", " ]c", " ]c", " [c", " v", "Escape", " x",
        "Ibefore", "Escape", "u", "C-r", " X", "u", " ]c", "]i", " x", " v"]
DETAIL = ["Tab", "q", " v", "F1", "F1", "Right", "Left", "]i", "[i", "c", "j", "Enter",
          "Escape", " v", "x", " v", "Escape", " X"]
CHOOSE = ["Tab", "q", " v", "c", "Down", "Enter", "Escape", " v", "c", "two", "Enter",
          "Escape", "gg", "Iα", "Escape", "u", "C-r", "u", "o", "Escape", "u", " X"]
REBASE = ["Tab", "q", "I雪", "Escape", "u", "C-r", " v", "Escape", "u", "Oabove",
          "Escape", "u", "C-r", " X"]
CASES = [
    ("range", notes()[4], EDIT),
    ("overlap", overlapping()[0], EDIT),
    ("detail", overlapping()[0], DETAIL),
    ("choose", overlapping()[0], CHOOSE),
    ("rebase", notes()[4], REBASE),
]


def trial(exe, reference, add, steps):
    with terminal(exe, reference, setup=prepare) as (root, view, send, _):
        calls = [add, request("get_editor_state")]
        (root / "tool-calls.json").write_text(json.dumps(calls))
        send(" A")
        wait(view, "Agent prompt")
        send("editor tools")
        send("Enter")
        wait(view, "Fixture answer 1.", "Worked for", "Ask a follow-up")
        state = replies(root)[1]["result"]["contentItems"][0]["text"]
        current = state["annotations"]["current"]
        turn = current["turn_id"]
        assert UUID(turn).version == 4 and not state["dirty"]
        frames = []
        for key in steps:
            send(key)
            # Some actions only change the caret or the selected note.
            time.sleep(0.15)
            lines, caret = view()
            frames.append(([line.replace(turn, "$TURN") for line in lines], caret))
        assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
    return frames


def compare(red, cases):
    passed = total = 0
    for name, add, steps in CASES:
        if cases and name not in cases:
            continue
        target = trial(red, True, add, steps)
        actual = trial(BINARY, False, add, steps)
        for i, (expected, result) in enumerate(zip(target, actual, strict=True)):
            total += 1
            if expected == result:
                passed += 1
                continue
            print(name, i, repr(steps[i]), "cursor", expected[1], result[1])
            for y, (left, right) in enumerate(zip(expected[0], result[0], strict=True)):
                if left != right:
                    print(f"row {y} Red {left!r}\n       K1 {right!r}")
        print(f"{name} compared {len(actual)} screens", flush=True)
    print(f"{passed}/{total} annotation screens matched.")
    if not total or passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases)
