"""Compare offline inline history, view changes and no-clobber JSON export."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

STEPS = [
    " H", "w", "v", "v", "v", "v", "v", "/ghost", "\x1b", "\x1b",
    " N", ":InlineHistoryExport trail.json\r", ":InlineHistoryExport trail.json\r",
    ":inline-history\r", (58, 20), "/ab", "\x1b", "q",
    (120, 40), ":InlineActivity\r", "q", ":inline-activity\r", "\x1b",
    ":InlineLast\r", ":inline-last\r",
]


def run(exe, reference):
    with first_launch(exe, reference) as (ed, config):
        root = config.parent.parent
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        states = []
        saved = root / "trail.json"
        original = None
        for step in STEPS:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            until = time.monotonic() + 0.13
            while time.monotonic() < until:
                ed.pump()
            if step == " H":
                ed.sees("No inline conversations")
            if step == ":InlineHistoryExport trail.json\r":
                if original is None:
                    ed.sees("exported inline history")
                    assert saved.stat().st_mode & 0o777 == 0o600
                    original = saved.read_bytes()
                    assert json.loads(original) == {"conversations": [], "sources": {}}
                    saved.write_bytes(b"do not overwrite")
                else:
                    ed.sees("could not export inline history")
                    assert saved.read_bytes() == b"do not overwrite"
            states.append((ed.screen.splitlines(), ed.cursor, ed.native_cursor))
        return states, original


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    old, expected = run(args.red.resolve(), True)
    print("Rust reference passed.", flush=True)
    new, actual = run(BINARY, False)
    assert expected == actual, (expected, actual)
    count = 0
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a == b:
            count += 1
            continue
        print(f"{i} {STEPS[i]!r} Red cursor {a[1:]}, K1 {b[1:]}")
        for y, (red, k1) in enumerate(zip(a[0], b[0]), start=1):
            if red != k1:
                print(f"Row {y}, Red {red!r}, K1 {k1!r}")
                break
    print(f"{count}/{len(old)} history screens and cursors matched. Export bytes and permissions matched.")
    if count != len(old):
        raise SystemExit(1)
