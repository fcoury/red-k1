"""Compare Edit history and the buffer affected by each selective revert."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_native import normalize
from agent_tools import BINARY, prepare, replies, terminal, wait
from agent_follow_test import script, NEW, STORY
from terminal_test import visible_columns


CASES = {
    "empty": ["a", "q"],
    "user": ["j", "r", "q", "u", "C-r"],
    "mixed": ["j", "j", "a", "j", "a", "r", "q"],
    "resize": [(125, 31), (65, 22), (53, 15), (96, 26), "q"],
    "details": ["Tab", "j", "j", "k", "Tab", "q"],
    "selection": ["Tab", "j", "v", "j", "j", "Escape", "W", "Tab", "q"],
    "panes": ["C-w", "l", "C-w", "h", "C-w", "z", "C-w", "z", "C-w", "o", "C-w", "o", "q"],
    "filter": ["/", "rqa", "BSpace", "Escape", "/", "story", "Enter", "r", "/", "Escape", "q"],
    "colon": ["/", "a:r", "Enter", "Escape", "q"],
    "conflict": ["r", "j", "r", "q"],
    "repopulate": ["j", "a", "a", "r", "q"],
    "help": ["?", "j", "Escape", "q"],
    "help-diff": ["Tab", "F1", "j", "Escape", "q"],
    "run-revert": ["?", "/", "revert", "Enter", "Enter", "q"],
    "narrow": ["?", "/", "narrow", "Enter", "Enter", "q"],
    "wrap": ["Tab", "F1", "/", "wrap", "Enter", "Enter", "q"],
    "pointer": [(59, 13, 0), (59, 13, 65), (59, 13, 65), (42, 3, 0), (29, 3, 32), (1, 3, 0), "q"],
}


def viewport(line, width):
    # tmux can return the clipped suffix of a previous, wider row on
    # either side. Compare every visible cell and the full expanded grid.
    end = len(line)
    if end <= width and line.isascii():
        return line.rstrip()
    while end and visible_columns(line[:end]) > width:
        end -= 1
    return line[:end].rstrip()


def trial(exe, reference, case):
    frames = []
    with terminal(exe, reference, setup=prepare, workspace="history") as (root, view, send, tmux):
        sent = case not in ("empty", "user", "repopulate")
        if case in ("mixed", "user", "repopulate"):
            send("iart ")
            send("Escape")
            wait(view, "art first", "NORMAL")
            if not sent:
                send("A two")
                send("Escape")
                wait(view, "first two", "NORMAL")
        if sent:
            script(root, "primary" if case == "mixed" else "jump")
            send(" A")
            wait(view, "Agent prompt")
            send("fix this story")
            send("Enter")
            wait(view, "Fixture answer 1.", "Worked for", absent=("Working…", "agent working", "Thinking…"))
            send("Tab")
            wait(view, "Tab edit")
        send(":AgentHistory")
        send("Enter")
        wait(view, "Edit history", "Changes", "revert edit")
        for key in [None, *CASES[case]]:
            if isinstance(key, tuple) and len(key) == 3:
                x, y, button = key
                send(f"\x1b[<{button};{x + 1};{y + 1}M")
                time.sleep(0.16)
            elif key is not None:
                send(key)
                time.sleep(0.5 if isinstance(key, tuple) else 0.16)
            size = tmux("display-message", "-p", "-t", "prompt:0", "#{pane_width} #{pane_height}")
            width, height = map(int, size.split())
            if isinstance(key, tuple) and len(key) == 2:
                assert (width, height) == key
            lines, caret = view()
            assert len(lines) == height
            frames.append(([normalize(viewport(row, width)) for row in lines], caret))
            assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
            if sent:
                assert (root / STORY).read_text() == NEW
        if case == "run-revert":
            assert "Reverted the agent edit in dir/story.txt" in frames[-2][0][-1]
        if case == "repopulate":
            assert frames[-1][0][0].strip().endswith("art first")
        if case == "filter":
            assert "1 edit in 1 file" in frames[-2][0][1]
            assert "Reverted" not in str(frames)
        data = replies(root) if sent else []
        return frames, json.loads(json.dumps(data).replace(str(root), "$PROJECT"))


def compare(red, cases):
    compared = known = failed = calls = 0
    for case in cases:
        left, expected = trial(red, True, case)
        right, actual = trial(BINARY, False, case)
        assert expected == actual
        calls += len(expected)
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            if case == "repopulate" and i in (3, 4):
                # Rust keeps the older detail after an empty filter. Both
                # editors select and revert the newer insertion. Require
                # the correct preview, and compare every other row.
                assert a[0][5].endswith("+ art") and b[0][5].endswith("+  two")
                assert a[0][:5] == b[0][:5] and a[0][6:] == b[0][6:] and a[1] == b[1]
                known += 1
                continue
            compared += 1
            if a == b:
                continue
            failed += 1
            print(case, i, a[1], b[1])
            for y, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {y} Red {old!r}\n       K1 {new!r}")
        print(case, len(left), "frames")
    print(f"{compared - failed}/{compared} history frames matched, {calls} replies and {known} corrected previews checked.")
    if failed or not compared:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
