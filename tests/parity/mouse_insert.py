"""Selection while typing must preserve the insertion point and undo boundaries."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mouse_selection import ESC, click, down, drag, up
from terminal_views import grid, difference, styled_cells
from git_dashboard import settle
from welcome import BINARY, first_launch

SELECT = drag(7, 1, 8, 1)
TEXT = "abcdef\n"
PASTE = ESC + "[200~Y" + ESC + "[201~"
CASES = {
    # Mouse selection, completion key, replacement, and contents at every save.
    "escape": (SELECT, ESC, "Y", ["XabYcdef", "Xabcdef", "abcdef"]),
    "yank": (SELECT, "y", "Y", ["XaYbcdef", "Xabcdef", "abcdef"]),
    "delete": (SELECT, "d", "Y", ["XaYdef", "Xadef", "Xabcdef", "abcdef"]),
    "cut": (SELECT, "x", "Y", ["XaYdef", "Xadef", "Xabcdef", "abcdef"]),
    "change": (SELECT, "c", "Y", ["XaYdef", "Xabcdef", "abcdef"]),
    "backward": (drag(8, 1, 7, 1), ESC, "Y", ["XaYbcdef", "Xabcdef", "abcdef"]),
    "release": (down(7, 1) + up(8, 1), ESC, "Y", ["XabYcdef", "Xabcdef", "abcdef"]),
    "end": (drag(7, 1, 71, 1), ESC, "Y", ["XabcdefY", "Xabcdef", "abcdef"]),
    "end-delete": (drag(8, 1, 71, 1), "d", "Y", ["XabY", "Xab", "Xabcdef", "abcdef"]),
    "end-change": (drag(8, 1, 71, 1), "c", "Y", ["XabY", "Xabcdef", "abcdef"]),
    "double": (click(8, 1, 2), ESC, "Y", ["XabcdeYf", "Xabcdef", "abcdef"]),
    "paste": (SELECT, ESC, PASTE, ["XabYcdef", "Xabcdef", "abcdef"]),
}


def run(exe, reference, case):
    selection, key, replacement, expected = CASES[case]
    frames, saved = [], []
    with first_launch(exe, reference, name="letter.txt", content=TEXT, options=[
        "key_hints.enabled=false", "completion.auto_trigger=false", "formatting.on_save=false",
    ]) as (ed, cfg):
        file = cfg.parents[1] / "letter.txt"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for step in ["iX", selection, key, replacement, ESC, ":w\r", *(["u", ":w\r"] * (len(expected) - 1))]:
            before = ed.frames
            ed.send(step, frame=False)
            if step == ":w\r":
                ed.wait(lambda: ed.frames > before and ed.lines.get(ed.rows, "").startswith("✓ "))
                saved.append(file.read_bytes())
            settle(ed, 0.12)
            if step != ":w\r":
                frames.append((*grid(ed), styled_cells(ed)))
        assert saved == [(line + "\n").encode() for line in expected], (case, exe.name, saved)
    return frames, saved


def compare(red, cases):
    passed = total = writes = 0
    for case in cases:
        old, a = run(red, True, case)
        new, b = run(BINARY, False, case)
        assert a == b
        writes += len(a)
        for i, (x, y) in enumerate(zip(old, new, strict=True)):
            total += 1
            if diff := difference(x, y):
                print(case, i, diff)
            else:
                passed += 1
    print(f"{passed}/{total} styled insert selection frames and {writes} exact saves.")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    opts = parser.parse_args()
    if not compare(opts.red.resolve(), opts.cases or CASES):
        raise SystemExit(1)
