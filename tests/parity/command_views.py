"""Compare search navigation, the palette grid and keyboard help through live owners."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        views = []
        for key in steps:
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            until = time.monotonic() + 0.15
            while time.monotonic() < until:
                ed.pump()
            views.append((ed.screen.splitlines(), ed.cursor, ed.native_cursor))
        return views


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
            if old == new:
                continue
            failed += 1
            print(f"{options} {key!r}: Red {old[1:]}, K1 {new[1:]}")
            for i, (a, b) in enumerate(zip(old[0], new[0]), 1):
                if a != b:
                    print(f"Row {i}\n  Red {a!r}\n  K1  {b!r}")
                    break
    print(f"{total-failed}/{total} search, command palette and shortcut grids matched.")
    if failed:
        raise SystemExit(1)
