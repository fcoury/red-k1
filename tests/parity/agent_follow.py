"""Replay the file preview over real writes and verify the subsequent prompt."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_native import normalize
from agent_tools import BINARY, messages, prepare, terminal, wait
from agent_follow_test import check_focus, script, STORY, NEW
from terminal_views import tmux_rows


CASES = {
    "jump": ["M-j", "M-j", "M-k", "M-q", "M-j", "M-q", "M-f", "M-f"],
    "draft": ["draft", "M-q", "M-j", "M-q"],
    "click": [(62, 10, 65), (62, 10, 65), (62, 10, 64), (58, 13, 0), "u", "C-r"],
    "create": ["M-q", "M-f"],
    "resize": [(68, 20), (125, 31), (96, 26), "M-j"],
    "late": ["M-f", "M-q", "M-f"],
    "clear": ["M-c", "M-f", "M-f"],
    "sessions": ["M-s", "Escape", "M-f", "M-f"],
    "restart": ["M-n", "M-f", "M-f"],
    "close": ["M-w", ":Agent", "Enter", "M-f"],
    "light": ["M-q", "M-k", "M-f", "M-f"],
    "repeat": ["M-q", "C-z", "M-q", "Escape", "M-j", "M-k", "M-q"],
    "context": ["M-q", "details", "Enter"],
    "primary": [],
    "unsaved": ["M-q", "M-f", "Tab", "q", "u", "C-r"],
}


def preview_colors(tmux):
    raw = tmux("capture-pane", "-p", "-e", "-t", "prompt:0")
    rows = list(tmux_rows(raw))
    head = rows[0][0]
    if "│" not in head or "Alt-q ask" not in head:
        return []
    first = head.index("│") + 1
    colors = []
    for y, (line, attrs) in enumerate(rows[:-2]):
        for x in range(first, len(line)):
            if line[x] != " ":
                colors.append((x, y, attrs[x]))
    return colors


def trial(exe, reference, case):
    def configure(root, helper, cfg):
        prepare(root, helper, cfg)
        path = cfg / "config.toml"
        theme = 'theme="red-light.json"\n' if case == "light" else ""
        follow = str(case != "late").lower()
        path.write_text(theme + path.read_text() + f"follow_tool_calls={follow}\nreduced_motion=true\n")
        script(root, case)

    with terminal(exe, reference, setup=configure, workspace="preview") as (root, view, send, tmux):
        frames = []

        def capture():
            lines, caret = view()
            frames.append(([normalize(row) for row in lines], caret, preview_colors(tmux)))

        if case == "unsaved":
            send("iuser ")
            send("Escape")
            wait(view, "NORMAL", "user first")
        else:
            send("jll")
        send(" A")
        wait(view, "Agent prompt")
        send("use the fixture")
        send("Enter")
        if case == "unsaved":
            wait(view, "Unsaved changes in", "Apply, keep unsaved")
            time.sleep(0.42)
            send("u")
        wait(view, "Worked for", "Fixture answer 1.", absent=(
            "agent working", "agent following", "Thinking…", "Working…", "Writing…",
        ))
        if case == "primary":
            wait(view, "README.txt · Created")
        capture()
        responses = check_focus(root, case)
        if case == "context":
            (root / "tool-calls.json").unlink()
        if case == "primary":
            wait(view, "dir/story.txt · Saved", "changed 03")
            capture()
        for key in CASES[case]:
            if isinstance(key, tuple) and len(key) == 3:
                x, y, button = key
                pos = f"{x + 1};{y + 1}"
                release = "" if button else f"\x1b[<0;{pos}m"
                send(f"\x1b[<{button};{pos}M" + release)
            elif isinstance(key, str) and key.startswith("M-"):
                tmux("send-keys", "-t", "prompt:0", key)
            else:
                send(key)
            if key == "M-n":
                wait(view, "Agent session started")
            elif key == "M-s":
                wait(view, "Cafe notes")
            elif case == "context" and key == "Enter":
                wait(view, "Fixture answer 2.", absent=("agent following", "Thinking…", "Working…", "Writing…"))
            else:
                time.sleep(0.16)
            capture()
            if case == "unsaved":
                assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
            elif case != "create":
                assert (root / STORY).read_text() == NEW
        turns = messages(root, "turn/start")
        assert len(turns) == (2 if case == "context" else 1)
        if case == "context":
            assert turns[0]["input"][1] == turns[1]["input"][1]
            assert "Active file: demo.txt" in turns[1]["input"][1]["text"]
            assert turns[1]["input"][0]["text"] == "About dir/story.txt at line 3: details"
        packets = json.loads(json.dumps([responses, turns]).replace(str(root), "$PROJECT"))
        return frames, packets


def compare(red, cases):
    count = failed = colored = replies = turns = 0
    for case in cases:
        expected, sent = trial(red, True, case)
        actual, received = trial(BINARY, False, case)
        assert sent == received, case
        replies += len(sent[0])
        turns += len(sent[1])
        for index, (a, b) in enumerate(zip(expected, actual, strict=True)):
            count += 1
            colored += bool(a[2])
            if a == b:
                continue
            failed += 1
            print(case, index, "caret", a[1], b[1], "styles equal", a[2] == b[2])
            for y, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {y} Red {old!r}\n       K1 {new!r}")
            for x, y in zip(a[2], b[2]):
                if x != y:
                    print("styles", x, y)
                    break
        print(case, len(expected), "frames")
    print(f"{count - failed}/{count} Follow frames matched, {colored} styled previews, {replies} replies, {turns} prompts.")
    if failed or not count:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
