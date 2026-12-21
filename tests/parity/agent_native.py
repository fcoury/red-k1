"""Compare native provider requests, dialog colors, choices and activity offline."""

import argparse
import json
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait
from agent_native_test import replies, sequence
from terminal_test import visible_columns
from terminal_views import tmux_rows


CASES = (
    "allow", "default", "escape", "repeat", "resolved", "queued", "details",
    "patch", "scroll", "updated", "bad", "restricted", "invalid_patch", "long_patch",
    "running", "failed", "cancelled", "light",
)
NO_PROMPT = {"bad", "restricted", "invalid_patch", "long_patch"}
SPINNER = re.compile(r"^ [⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏]")


def normalize(line):
    if SPINNER.match(line):
        line = SPINNER.sub(" ⠋", line)
        line = re.sub(r" · \d+s(?= +│)", " · 0s", line)
    return re.sub(r"^ Worked for (?:<1|\d+)s +(?=│)", lambda m: " Worked for Ns".ljust(len(m[0])), line)


def dialog_styles(tmux):
    """Decode tmux's true-color runs and keep the complete dialog rectangle."""
    raw = tmux("capture-pane", "-p", "-e", "-t", "prompt:0")
    colors = []
    inside = False
    for plain, cells in tmux_rows(raw):
        if "┌" in plain and "Agent approval" in plain:
            start = plain.index("┌")
            inside = True
        if not inside:
            continue
        edge = plain[start]
        assert edge in "┌│└"
        end = plain.rindex({"┌": "┐", "│": "│", "└": "┘"}[edge], start + 1)
        # At narrow widths the editor divider can be to the right of the box.
        if edge == "┌":
            width = end - start + 1
        if edge == "│":
            end = next(i for i in range(start + 1, end + 1)
                       if plain[i] == "│" and visible_columns(plain[start:i + 1]) == width)
        colors.append(cells[start:end + 1])
        if edge == "└":
            break
    assert len(colors) >= 4 and all(38 in dict(cell) and 48 in dict(cell) for row in colors for cell in row)
    return colors


def trial(exe, reference, case):
    native = case != "restricted"

    def prepare(root, helper, cfg):
        setup(native)(root, helper, cfg)
        if case == "light":
            path = cfg / "config.toml"
            path.write_text('theme="red-light.json"\n' + path.read_text())
        (root / "server-events.json").write_text(json.dumps(sequence(case)))

    frames = []
    with terminal(exe, reference, setup=prepare) as (root, view, send, tmux):
        def frame(*need, done=False):
            if done:
                lines, caret = wait(view, "Worked for", "Fixture answer 1.", "Ask a follow-up",
                                    absent=("Agent approval", "agent working", "Thinking…", "Working…", "Writing…"))
            else:
                lines, caret = wait(view, "Agent approval", "Allow once", *need)
            frames.append(([normalize(row) for row in lines], caret, [] if done else dialog_styles(tmux)))

        send(" A")
        wait(view, "Agent prompt")
        send("local permission")
        send("Enter")
        if native:
            wait(view, "Trust this workspace?")
            assert not messages(root, "turn/start")
            time.sleep(0.42)
            send("Right")
            send("Enter")
        if case not in NO_PROMPT:
            frame()
            assert not replies(root)
            time.sleep(0.42)
            if case == "scroll":
                for key in ("Down", "Down", "Up", (68, 18), "Down", (96, 26)):
                    send(key)
                    time.sleep(0.14)
                    frame()
            if case == "queued":
                (root / "another").touch()
            if case not in ("default", "cancelled", "escape"):
                send("Right")
                time.sleep(0.12)
                frame()
            if case in ("resolved", "updated"):
                (root / "withdraw").touch()
                frame("replacement" if case == "resolved" else "+edited")
                time.sleep(0.42)
            send({"cancelled": "n", "escape": "Escape"}.get(case, "Enter"))
            if case in ("repeat", "queued"):
                frame("repeat once" if case == "repeat" else "another")
                time.sleep(0.42)
                send("Enter")
        frame(done=True)
        data = replies(root)
        assert len(data) == sum("wait_for" in step for step in sequence(case))
        assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
        assert not any((root / name).exists() for name in ("new.txt", "renamed file"))
        return data, frames


def compare(red, cases):
    total = count = styled = failed = 0
    for case in cases:
        expected, left = trial(red, True, case)
        actual, right = trial(BINARY, False, case)
        assert expected == actual, (case, expected, actual)
        for index, (a, b) in enumerate(zip(left, right, strict=True)):
            total += 1
            styled += bool(a[2])
            if a == b:
                continue
            failed += 1
            print(case, index, "caret", a[1], b[1], "style match", a[2] == b[2])
            for row, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {row} Red {old!r}\n       K1 {new!r}")
        count += len(actual)
        print(f"{case} compared {len(actual)} replies and {len(left)} screens")
    print(f"{total - failed}/{total} screens matched, including {styled} styled dialogs. {count} replies matched.")
    if failed or not total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
