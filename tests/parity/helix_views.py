"""Compare Helix prompts, ranges, window keys and source colors with Rust Red."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import STYLE, capture, difference, grid
from welcome import BINARY, first_launch

TEXT = "foo 👋 foo\nsecond\nlast\n"
ESC = "\x1b"
WIN = "\x17"
MULTIPLE = ["%", "sfoo\r", "cbar", ESC, "u", "U", ";", "v", "l", ESC]
CASES = {
    "multiple": MULTIPLE,
    "light": MULTIPLE,
    "selection": ["v", "l", "l", "j", "k", ";", "v", "h", "h", "l", "g", "g", "i", "z", ESC],
    "pending": [" ", ESC, "g", ESC, "z", ESC, "]", ESC, "i", "F", ESC],
    "leader": [" w", ESC, " wv", WIN + "w", WIN + "q", " B", ESC, " o", ESC, " z", ESC],
    "split": [WIN + "n", "v", WIN + "h", WIN + "e", "l", WIN + "t", WIN + "o"],
    "query": [":", "w", ESC, "/", "foo", "\r", "n", "v", "l", ESC],
    "filter": ["s", "fo", ESC, "S", ESC, "?", ESC, "K", ESC],
    "eof": [(24, 17), "4l", "j", "j", "k", "k", "v", "j", ESC],
    "wrap": [(24, 17), "4l", "j", "j", "k", "k", "v", "j", ESC],
}


def painted(ed):
    # The session client's cursor detector knows the default block colors.
    # Check the actual source cells too. The primary caret can be adjusted
    # for contrast, and every secondary range has a caret of its own.
    colors = []
    for row in range(1, ed.rows - 1):
        cells = []
        for flags, fg, bg, text in STYLE.findall(ed.ansi_rows[row]):
            cells.extend([(flags, fg, bg)] * len(text.decode()))
        # Include the cell after the last glyph for ranges that select LF.
        end = max(5, len(ed.lines.get(row, "")) + 1)
        colors.extend((row, i, style) for i, style in enumerate(cells[:end]))
    assert colors
    return *grid(ed), colors


def trial(exe, reference, case):
    text = "abcdefghijklmnopqrstuvwxyz" * 6 + "\n" if case in ("wrap", "eof") else TEXT
    options = ["editing_model=helix", "key_hints.delay_ms=45"]
    if case == "wrap":
        options.append("wrap=true")
    if case == "light":
        options.append("theme=red-light.json")
    with first_launch(exe, reference, options=options, content=text) as (ed, _):
        return capture(ed, CASES[case], painted)


def compare(red, cases):
    failed = total = 0
    for case in cases:
        old = trial(red, True, case)
        new = trial(BINARY, False, case)
        for key, a, b in zip(CASES[case], old, new, strict=True):
            total += 1
            if diff := difference(a, b):
                print(f"{case} {key!r} {diff}")
                failed += 1
    print(f"{total - failed}/{total} Helix screens, cursors and styled source cells matched.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
