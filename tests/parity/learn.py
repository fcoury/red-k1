"""Run Red's Essentials track in both editors and compare its saved state."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

STEPS = [
    "q", ":learn\r", "j", "1", "\r",
    "i", "z", "\x1b", "u", ":learn next\r",
    "$", "x", "u", "\x12", ":learn next\r",
    ":commands\r", "toggle line wrap", "\r", "\x1bOP", "\x1b", ":learn next\r",
    "A", "First save", "\x1b", ":w\r", "A", " second", "\x1b", ":w\r",
    ":learn next\r", "q",
]


def run(exe, reference):
    records = []
    with tempfile.TemporaryDirectory(prefix="rk-lessons-") as temporary:
        scratch = Path(temporary).resolve()
        with first_launch(exe, reference, scratch) as (ed, folder):
            for key in STEPS:
                ed.send(key, frame=False)
                end = time.monotonic() + 0.13
                while time.monotonic() < end:
                    ed.pump()
                prefs = json.loads((folder / "preferences.json").read_text())
                ids = prefs.get("learn_completed_lessons", [])
                notes = list(scratch.glob("red-learn-*/practice.txt"))
                assert len(notes) <= 1
                saved = notes[0].read_bytes() if notes else None
                records.append((key, ids, saved))
            ed.sees("untouched")
            assert len(ids) == 4
            assert not list(scratch.glob("red-learn-*"))
        assert [saved for key, _, saved in records if key == ":w\r"] == [
            b"Today I learned:First save\n",
            b"Today I learned:First save second\n",
        ]
    return records


def compare(red):
    expected = run(red, True)
    observed = run(BINARY, False)
    for step, (left, right) in enumerate(zip(expected, observed, strict=True)):
        if left != right:
            raise AssertionError(f"Step {step} differed. Red {left!r}, K1 {right!r}")
    print(f"{len(expected)} Essentials checkpoints, 4 completed lessons and two disposable saves matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    compare(args.red.resolve())
