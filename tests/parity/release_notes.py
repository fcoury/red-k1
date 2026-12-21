"""Compare release-panel navigation and layout across different release streams."""

import argparse
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

ESC = "\x1b"


def run(exe, reference):
    with first_launch(exe, reference) as (ed, _):
        ed.send("q")
        ed.sees("untouched")
        states = []

        def send(key):
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            until = time.monotonic() + 0.18
            while time.monotonic() < until:
                ed.pump()
            assert ed.proc.poll() is None, ed.screen

        def view():
            lines = ed.screen.split("\n")
            top = next(i for i, text in enumerate(lines) if "╭ RELEASE" in text)
            bottom = next(i for i, text in enumerate(lines) if "╰" in text and "╯" in text)
            start = lines[top].index("╭")
            stop = lines[top].index("╮")
            assert lines[bottom][start] == "╰" and lines[bottom][stop] == "╯", ed.screen
            assert re.search(r"v\d+\.\d+\.\d+ ╮", lines[top]), ed.screen
            if not reference:
                assert "v0.1.0" in lines[top]
            tabs = next(i for i, text in enumerate(lines) if "Full changelog" in text or " Changes " in text)
            # The two release bodies have different lengths. Check the actual
            # height and centering against the same geometry rule in each editor.
            progress = re.search(r"(\d+)–(\d+) of (\d+)", ed.screen)
            body = tabs + 2
            occupied = [i for i in range(body, bottom - 1) if lines[i][start + 1:stop].strip()]
            count = int(progress[3]) if progress else (occupied[-1] - body + 1 if occupied else 0)
            height = min(ed.rows - 5, 30, max(count + 10, 20))
            assert bottom - top == height + 1, (ed.rows, top, bottom, count, ed.screen)
            assert top == (ed.rows - height - 4) // 2
            return start, stop, lines[top + 1:tabs + 1], ed.cursor

        def tab(label):
            assert label in ed.screen, (label, ed.screen)
            states.append((label, view()))

        def click(text):
            for y, row in ed.lines.items():
                if y <= ed.rows and text in row:
                    x = row.index(text) + 1
                    send(f"{ESC}[<0;{x};{y}M{ESC}[<0;{x};{y}m")
                    return
            raise AssertionError((text, ed.screen))

        send(":changelog\r")
        tab("Tab Changelog")
        for key in ("j", "k", "G", "g", ESC + "[6~", ESC + "[5~"):
            send(key)
            info = re.search(r"(\d+)–(\d+) of (\d+)", ed.screen)
            assert info, ed.screen
            first, last, total = map(int, info.groups())
            states.append((key, first == 1, last == total, last - first))
        for key in (ESC + "[C", ESC + "[D"):
            send(key)
            tab("Tab Changelog")
        send("\t")
        tab("Tab Highlights")
        send(ESC + "[Z")
        tab("Tab Changelog")
        click("Full changelog")
        tab("Tab Highlights")
        click("Highlights")
        tab("Tab Changelog")
        for dims in ((60, 20), (39, 15), (26, 9), (22, 8), (96, 26)):
            send(dims)
            states.append((dims, view()))
        send(ESC + "OP")
        ed.sees("Keyboard shortcuts")
        ed.sees("Tab          Changelog")
        states.append(("F1", [line[line.index("││"):] for line in ed.screen.splitlines()
                              if "││" in line and "Changelog" in line]))
        send(ESC)
        tab("Tab Changelog")
        send(ESC + "[<0;1;1M" + ESC + "[<0;1;1m")
        ed.wait(lambda: "RELEASE NOTES" not in ed.screen)
        states.append(("outside", ed.screen, ed.cursor))
        send(":whats-new\r")
        tab("Tab Changelog")
        send("q")
        states.append(("quit", ed.screen, ed.cursor))
        assert "RELEASE NOTES" not in ed.screen
        for dims in ((26, 10), (26, 11), (25, 14)):
            send(dims)
            send(":changelog\r")
            states.append((dims, "╭ RELEASE" in ed.screen, ed.lines.get(ed.rows, "")))
            send(ESC)
        return states


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    expected = run(args.red.resolve(), True)
    actual = run(BINARY, False)
    failed = 0
    for a, b in zip(expected, actual, strict=True):
        if a != b:
            print(f"Red {a}\nK1  {b}")
            failed += 1
    print(f"{len(actual) - failed}/{len(actual)} release control checkpoints matched.")
    if failed:
        raise SystemExit(1)
