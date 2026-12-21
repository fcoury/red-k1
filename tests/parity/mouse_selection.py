"""Replay pointer selections through both v5 clients, then check the saved paste and undo."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

TEXT = "alpha beta gamma\nsecond line\nx (a + b) y\n    spaced\nend\n"
ESC = "\x1b"


def down(x, y, button=0):
    return f"{ESC}[<{button};{x};{y}M"


def up(x, y, button=0):
    return f"{ESC}[<{button};{x};{y}m"


def click(x, y, count=1, button=0):
    return (down(x, y, button) + up(x, y, button)) * count


def drag(x, y, a, b, clicks=1, button=0):
    return click(x, y, clicks - 1) + down(x, y, button) + down(a, b, 32 + button) + up(a, b, button)


CASES = {
    "word": [click(12, 1, 2)],
    "triple": [click(12, 1, 3)],
    "four": [click(12, 1, 4)],
    "open-pair": [click(7, 3, 2)],
    "close-pair": [click(13, 3, 2)],
    "spaces": [click(6, 4, 2)],
    "last-row": [click(5, 17, 2)],
    "word-left": [drag(12, 1, 6, 1, 2)],
    "word-right": [drag(12, 1, 18, 1, 2)],
    "word-back": [drag(9, 2, 12, 1, 2)],
    "line-forward": [drag(11, 1, 8, 3, 3)],
    "line-back": [drag(7, 3, 11, 1, 3)],
    "triple-gv": [click(9, 2, 3), ESC, "gv"],
    "release-only": [down(6, 1) + up(10, 1)],
    "release-beyond": [down(6, 1) + down(8, 1, 32) + up(10, 1)],
    "reverse": [drag(12, 1, 6, 1)],
    "second-newline": [drag(5, 2, 45, 2)],
    "multi-line": [drag(6, 1, 8, 2)],
    "shift-return": [drag(6, 1, 15, 1), click(5, 1, button=4)],
    "ordinary": [drag(12, 1, 16, 1)],
    "cancel": [click(12, 1), "j", click(12, 1), "v", "ll"],
    "different": [click(12, 1), click(13, 1), "v", "l"],
    "adjust": [drag(12, 1, 17, 1), "l", ESC, "gv"],
    "block": [drag(6, 1, 10, 3, button=8)],
    "block-back": ["6l", click(7, 2, button=8)],
    "block-four": [drag(12, 1, 14, 3, clicks=4)],
    "shift-tie": [drag(6, 1, 12, 1), click(9, 1, button=4)],
    "shift-end": [drag(6, 1, 12, 1), click(11, 1, button=4)],
    "shift-start": [drag(6, 1, 12, 1), click(7, 1, button=4)],
    "close-and-adjust": [click(13, 3, 2), "h"],
    "stray": [up(12, 1) + down(14, 1, 32), click(8, 1), "v", "l"],
    "shift": [click(6, 1), click(15, 1, button=4)],
    "wrap": [(18, 12), click(6, 2, 2)],
    "tab": [drag(6, 1, 8, 1)],
    "utf8": [click(11, 1, 2)],
    "utf8-drag": [drag(6, 1, 12, 1)],
    "final-end": [drag(5, 5, 52, 5)],
    "past-end": [drag(7, 1, 52, 1)],
    "past-end-back": [drag(32, 1, 12, 1)],
    "light": [click(12, 1, 2)],
    "nord": [click(12, 1, 2)],
}


def run(exe, reference, case):
    text = TEXT
    if case == "tab":
        text = "\tfirst\nsecond\nend\n"
    if case.startswith("utf8"):
        text = "a雪é foo_bar café\nmore\nend\n"
    # A trailing space is part of the selected text. Keep save-time
    # formatting from trimming it or adding a separate undo transaction.
    options = ["key_hints.enabled=false", "tabstop=6", "formatting.on_save=false"]
    if case in ("light", "nord"):
        options.append("theme=red-light.json" if case == "light" else "theme=nord.json")
    saved, frames = [], []
    with first_launch(exe, reference, content=text, options=options) as (ed, cfg):
        file = cfg.parents[1] / "demo.txt"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for step in [*CASES[case], "y", "G$p", ":w\r", "u", ":w\r"]:
            before = ed.frames
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            if step == ":w\r":
                ed.wait(lambda: ed.frames > before and ed.lines.get(ed.rows, "").startswith("✓ ")
                        and "[+]" not in ed.lines.get(ed.rows - 1, ""))
                settle(ed, 0.11)
                saved.append(file.read_bytes())
                continue
            settle(ed, 0.12)
            frames.append((*grid(ed), styled_cells(ed)))
        assert saved[-1] == text.encode(), (case, exe, saved, [f[0][-2:] for f in frames])
    return frames, saved


def compare(red, cases):
    matched = total = writes = 0
    for case in cases:
        expected, a = run(red, True, case)
        actual, b = run(BINARY, False, case)
        if a == b:
            writes += len(a)
        else:
            print(case, "saved", a, b)
        for i, (old, new) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if diff := difference(old, new):
                print(case, i, diff)
            else:
                matched += 1
    print(f"{matched}/{total} styled mouse selection screens, {writes}/{2*len(cases)} saves.")
    return matched == total and writes == 2 * len(cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    if not compare(options.red.resolve(), options.cases or CASES):
        raise SystemExit(1)
