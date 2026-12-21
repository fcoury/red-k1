"""Compare the bundled Agent's review picker, file links and edit navigation."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_follow_test import check_focus, NEW, README, script, STORY
from agent_native import normalize
from agent_tools import BINARY, prepare, terminal, wait


CASES = ("picker", "multi", "matching-line", "matching-file", "source", "created")


def trial(exe, reference, case):
    multiple = case not in ("picker", "matching-line")
    request = "primary" if multiple else "jump"
    frames = []
    with terminal(exe, reference, setup=prepare, workspace="review") as (root, view, send, _):
        def capture(key=None):
            if key is not None:
                send(key)
                time.sleep(0.18)
            lines, caret = view()
            frames.append(([normalize(row) for row in lines], caret))
            assert (root / STORY).read_text() == NEW
            if multiple:
                assert (root / README).read_text() == "summary\nbody\n"

        def click(label):
            lines, _ = view()
            row = next(i for i, line in enumerate(lines) if label in line)
            pos = f"9;{row + 1}"
            send(f"\x1b[<0;{pos}M\x1b[<0;{pos}m")

        script(root, request)
        send("jll")
        send(" A")
        wait(view, "Agent prompt")
        send("fix this story")
        send("Enter")
        wait(view, "Worked for", "Fixture answer 1.", "Review",
             absent=("Working…", "Thinking…", "agent working", "Writing…"))
        replies = check_focus(root, request)
        capture()
        if case in ("source", "created"):
            target, pos = (README, "1:1") if case == "created" else (STORY, "3:1")
            click("Created README" if case == "created" else "Modified dir/")
        else:
            if case.startswith("matching-"):
                send("Tab")
                send(":AgentChanges")
                send("Enter")
            else:
                click("Review")
            wait(view, "Agent changes", "Jump to an edited line")
            capture()
            if case == "matching-file":
                capture("README")
                target, pos = README, "1:1"
            elif case == "matching-line":
                capture("20")
                target, pos = STORY, "20:1"
            else:
                capture("Down")
                capture("Down")
                target, pos = STORY, "33:1"
            send("Enter")
        wait(view, pos, absent=("Agent changes",))
        capture()
        assert target in frames[-1][0][-2]
        if case in ("source", "created"):
            capture("u")
            assert "[+]" in frames[-1][0][-2]
            capture("C-r")
            assert "[+]" not in frames[-1][0][-2]
        else:
            capture("j")
        return frames, json.loads(json.dumps(replies).replace(str(root), "$PROJECT"))


def compare(red, cases):
    count = failed = replies = 0
    for case in cases:
        expected, left = trial(red, True, case)
        actual, right = trial(BINARY, False, case)
        assert left == right
        replies += len(left)
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            count += 1
            if a == b:
                continue
            failed += 1
            print(case, i, a[1], b[1])
            for y, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {y} Red {old!r}\n       K1 {new!r}")
    print(f"{count - failed}/{count} Agent change screens matched and {replies} tool replies matched.")
    if failed or not count:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
