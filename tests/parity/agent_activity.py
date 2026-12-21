"""Exercise action links from keyboard and mouse, with local provider messages."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_native import normalize
from conversation import BINARY, messages, setup, terminal, wait
from agent_activity_test import commands
from terminal_views import tmux_rows


CASES = ("keyboard", "pointer", "pointer-light", "command", "turns", "turns-light", "inspector", "action-focus")


def prepare(case):
    def configure(root, helper, cfg):
        setup(True)(root, helper, cfg)
        # Workspace trust has its own integration test. Only this disposable
        # workspace is associated with this fixture's preferences.
        prefs = cfg / "preferences.json"
        prior = json.loads(prefs.read_text())
        prefs.write_text(json.dumps({**prior, "native_codex_workspaces": [str(root)]}))
        if case.endswith("-light"):
            config = cfg / "config.toml"
            config.write_text('theme="red-light.json"\n' + config.read_text())
        events = commands(case == "inspector")
        (root / "server-events.json").write_text(json.dumps(events))
    return configure


def styles(tmux, width):
    raw = tmux("capture-pane", "-p", "-e", "-t", "prompt:0")
    samples = []
    for row, (text, colors) in enumerate(tmux_rows(raw)):
        if "Worked for" in text:
            continue
        # Tmux can discard the foreground of blank cells. Keep their
        # background, including the padding on each user message.
        for column, ch in enumerate(text[:width]):
            attrs = colors[column]
            if ch == " ":
                attrs = tuple(pair for pair in attrs if pair[0] == 48)
            samples.append((row, column, attrs))
    return samples


def trial(exe, reference, case):
    frames = []
    with terminal(exe, reference, setup=prepare(case)) as (root, view, send, tmux):
        def frame(key=None, *, inspector=False):
            if key is not None:
                send(key)
            time.sleep(0.18)
            lines, caret = view()
            if inspector:
                colors = []
            else:
                width = lines[0].index("│")
                colors = [p for p in styles(tmux, width) if p[0] < len(lines) - 2]
            frames.append(([normalize(row) for row in lines], caret, colors))

        def click(x, y, inspector=False):
            pos = f"{x + 1};{y + 1}"
            frame(f"\x1b[<0;{pos}M\x1b[<0;{pos}m", inspector=inspector)

        send(" A")
        wait(view, "Agent prompt")
        send("review activity")
        send("Enter")
        wait(view, "Fixture answer 1.", "Worked for", "Ask a follow-up", absent=("agent working", "Thinking…", "Working…", "Writing…"))
        frame()
        if case == "keyboard":
            for key in ("Tab", "j", "Enter", "Enter", "Enter", "j", "Enter", "Tab"):
                frame(key)
        elif case.startswith("pointer"):
            for y in (7, 7, 8):
                click(8, y)
            click(8, 10, inspector=True)
            frame("q", inspector=True)
        elif case == "action-focus":
            click(8, 7)
            for key in ("Enter", "a", "test", "Escape", "Escape", "Escape"):
                frame(key)
        elif case == "inspector":
            click(8, 7)
            detail = next(i for i, line in enumerate(view()[0]) if "View all details…" in line)
            click(8, detail, inspector=True)
            assert "Agent activity" in view()[0][0]
            click(4, 4, inspector=True)
            assert "Exit 1 · second" in "\n".join(view()[0])
            click(4, 3, inspector=True)
            for key in ("j", "k", (68, 20), "j", (105, 28), "Escape"):
                frame(key, inspector=True)
        elif case == "command":
            for key in ("Tab", ":AgentActivity", "Enter", "Tab"):
                frame(key)
        else:
            frame((126, 43))
            frame("more activity")
            send("Enter")
            wait(view, "Fixture answer 2.", "Worked for", "Ask a follow-up", absent=("agent working", "Thinking…", "Working…", "Writing…"))
            frame()
            for key in ("Tab", "j", "G", "g", "Tab"):
                frame(key)
        assert len(messages(root, "turn/start")) == (2 if case.startswith("turns") else 1)
        assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
        assert "[+]" not in "\n".join(view()[0])
    return frames


def compare(red, cases):
    total = failed = checked = 0
    for case in cases:
        left = trial(red, True, case)
        right = trial(BINARY, False, case)
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            total += 1
            checked += bool(a[2])
            if a == b:
                continue
            failed += 1
            print(case, i, "caret", a[1], b[1], "style match", a[2] == b[2])
            for row, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {row} Red {old!r}\n       K1 {new!r}")
            if a[2] != b[2]:
                for x, y in zip(a[2], b[2]):
                    if x != y:
                        print("first style difference", x, y)
                        break
        print(case, len(left), "frames")
    print(f"{total - failed}/{total} Agent activity screens matched, including {checked} pane style checks.")
    if failed or not total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or CASES)
