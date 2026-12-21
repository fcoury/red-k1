"""Compare the whole visible terminal and cursor through a live pane workflow."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

PANE = "\x17"
STEPS = [
    "q", PANE + "v", PANE + ">", PANE + "r", "h", "l", "\x1b",
    PANE + "_", PANE + "=", PANE + "z", PANE + "z", PANE + "H", PANE + "s",
    PANE + "r", "j", "k", "\r", PANE + "c", PANE + "o",
    PANE + "v", "\x1b[<0;48;3M", "\x1b[<32;61;4M", "\x1b[<0;61;4m",
    (119, 31), PANE + "s", PANE + "K", PANE + "=", PANE + "w", PANE + "o",
]


def run(exe, reference):
    results = []
    with first_launch(exe, reference) as (ed, _):
        for key in STEPS:
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            until = time.monotonic() + (0.20 if isinstance(key, tuple) else 0.095)
            while time.monotonic() < until:
                ed.pump()
            assert ed.cursor is not None, (key, ed.screen, ed.native_cursor)
            results.append((ed.screen.split("\n"), ed.cursor, ed.native_cursor))
    return results


def compare(red):
    old = run(red, True)
    new = run(BINARY, False)
    failures = []
    for i, (left, right) in enumerate(zip(old, new, strict=True)):
        if left == right:
            continue
        failures.append(i)
        print(f"Step {i} {STEPS[i]!r}, Red cursor {left[1]}, K1 cursor {right[1]}")
        for row, (a, b) in enumerate(zip(left[0], right[0], strict=True), 1):
            if a != b:
                print(f"Row {row} Red {a!r}")
                print(f"Row {row} K1  {b!r}")
                break
    print(f"{len(old)-len(failures)}/{len(old)} pane screens and cursor positions matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    compare(args.red.resolve())
