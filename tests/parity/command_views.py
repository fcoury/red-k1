"""Compare search navigation, the palette grid and keyboard help through live owners."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference
from welcome import BINARY, first_launch

TEXT = "fn main() {\n    helper();\n    helper();\n}\n"
STEPS = [
    "/helper\r", ":noh\r", "n", ":nohlsearch\r", "N",
    ":command-palette\r", "wrap", (60, 20), (37, 16), (144, 42),
    "\x1b", " ?", "\x1b[6~", "\x1b[6~", "zzzzzzz", "\x1b",
    (96, 26), ":keyboard-shortcuts\r", "/undo", "\x1b", "\x1b",
]


def compare(exe, reference, steps, options):
    with first_launch(exe, reference, name="main.rs", content=TEXT, options=options) as (ed, _):
        return capture(ed, steps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    failed = total = 0
    for options, steps in [
        ([], STEPS),
        (
            ['picker.input_position="top"'],
            [" ?", "theme", "\x1b", " ?", "undo", "\x1b", " ?", "search", "\x1b"],
        ),
    ]:
        expected = compare(args.red.resolve(), True, steps, options)
        actual = compare(BINARY, False, steps, options)
        for key, old, new in zip(steps, expected, actual, strict=True):
            total += 1
            diff = difference(old, new)
            if diff:
                failed += 1
                print(f"{options} {key!r} {diff}")
    print(f"{total-failed}/{total} search, command palette and shortcut grids matched.")
    if failed:
        raise SystemExit(1)
