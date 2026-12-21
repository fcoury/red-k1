"""Compare Explore navigation, shortcut help and pointer input over protocol v5."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

SOURCE = """struct Entry { value: usize }

fn helper(x: usize) -> Entry {
    Entry { value: x + 1 }
}

fn run() {
    let one = helper(1);
    let two = helper(2);
    println!("{}", one.value + two.value);
}

fn main() {
    run();
}
"""
NOTE = "# Alpha\n\n## Longer title\n\nsome text\n\n### Three\n\nbody\n"


def click(x, y):
    return f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m"


# Compare the complete grid, including unchanged cells that surround the
# shortcut browser. A jump must not alter the underlying file.
SCENARIOS = [
    ("main.rs", SOURCE, [
        (":explore on\r", "top of the file"),
        ("7j15l", "8:16"),
        (" ef", "Following helper (2)"),
        (" ej", "9:15"),
        (" ek", "8:15"),
        (" ed", "3:4"),
        (" eb", "trail · helper"),
        (" en", "3:4"),
        (" es", "Dim on."),
        (":explore refresh\r", "Re-read this file."),
        (":explore type\r", "→ Entry"),
        (":explore help\r", "Go to written type"),
        ("\x1b", "main.rs:1"),
        (":explore off\r", "Code explore off."),
    ]),
    ("main.rs", SOURCE, [
        (":explore on\r", "top of the file"),
        (click(21, 8) * 2, "following helper"),
        (click(75, 20), "9:15"),
        (click(75, 14), "3:4"),
        (" eb", "9:15"),
        (" en", "3:4"),
        (" eq", "Code explore off."),
    ]),
    ("guide.md", NOTE, [
        (":explore on\r", "Outline"),
        ("4j", "5:1"),
        (click(76, 6), "→ Three"),
        (" eb", "trail · guide.md"),
        (" en", "trail · Three"),
    ]),
]


def run(exe, reference):
    screens = []
    for name, source, steps in SCENARIOS:
        with first_launch(exe, reference, name=name, content=source) as (ed, _):
            ed.send("q")
            ed.wait(lambda: "Take the guided tour" not in ed.screen)
            for keys, expected in steps:
                ed.send(keys)
                ed.sees(expected)
                until = time.monotonic() + 0.1
                while time.monotonic() < until:
                    ed.pump()
                assert "[+]" not in ed.screen
                screens.append((ed.screen.splitlines(), ed.cursor, ed.native_cursor))
    return screens


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    old = run(args.red.resolve(), True)
    new = run(BINARY, False)
    count = 0
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a == b:
            count += 1
            continue
        print(f"Step {i} Red cursor {a[1:]}, K1 {b[1:]}")
        for y, (red, k1) in enumerate(zip(a[0], b[0]), start=1):
            if red != k1:
                print(f"Row {y}, Red {red!r}, K1 {k1!r}")
                break
    print(f"{count}/{len(old)} Explore screens and cursor positions matched.")
    if count != len(old):
        raise SystemExit(1)
