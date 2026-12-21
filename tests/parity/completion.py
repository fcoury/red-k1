"""Compare insert-mode word completion in isolated terminal owners."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference, menu_grid
from welcome import BINARY, first_launch

ESC = "\x1b"
DOWN, UP = ESC + "[B", ESC + "[A"
WORDS = "algebra alpine alpha alphabet ALPHA beta\nstart\n"
MANY = " ".join(f"item{i:02}" for i in range(15)) + "\nstart\n"
CASES = [
    ("typing", WORDS, [], ["GA a", "l", DOWN, "\t", ESC, "u", "\x12"]),
    ("accept", WORDS, [], ["GA al", "\x0e", "\x10", "\r", ESC, "u"]),
    ("dismiss", WORDS, [], ["GA al", "\x05", "!", ESC, "u"]),
    ("manual", WORDS, ["completion.auto_trigger=false"], ["GA al", "\x00", UP, "\t", ESC]),
    ("threshold", WORDS, ["completion.min_prefix_length=3"], ["GA al", "p", "h", "\x7f", "\x05", ESC]),
    ("disabled", WORDS, ["completion.enabled=false"], ["GA a", "\x00", "l", ESC]),
    ("no-words", WORDS, ["completion.buffer_words=false"], ["GA a", "\x00", ESC]),
    ("limit", WORDS, ["completion.max_buffer_words=2"], ["GA al", DOWN, DOWN, "\r", ESC]),
    ("page", MANY, [], ["GA it", ESC + "[6~", DOWN, ESC + "[5~", "\t", ESC]),
    ("unicode", "éclair école écume\n界 β\n", [], ["GA é", "c", DOWN, "\t", ESC]),
    ("edge", "aardvark aardwolf\na very long prefix at the right ", [], [(38, 12), "GAa", "\t", ESC]),
    ("above", "amber ambitious ambergris\n" + "one\n" * 19 + "start\n", [], ["GA am", DOWN, "\t", ESC]),
    ("flip", "amber ambitious ambergris\n" + "one\n" * 20 + "start\n", [],
     ["GA am", DOWN, "\t", ESC]),
    ("miss", "first line\nFoo\n", [], ["iA", "B", "C", "\x7f", "\x7f", "\x05", ESC]),
    ("next", WORDS, [], ["GA a", "z", "z", " ", "b", "e", "\x7f", "\x05", ESC]),
    ("long", "first line\n", [], ["iА", "Б", "В", "Г", "Д", "Е", ESC]),
    ("empty", WORDS, [], ["GA al", "x", "\t", ESC, "u"]),
    ("restore", WORDS, [], ["GA al", "x", "\x7f", "p", "h", "\t", ESC]),
    ("light", WORDS, ['theme="red-light.json"'], ["GA al", DOWN, "\t", ESC]),
    ("fuzzy", WORDS, [], ["GA a", "p", "h", "\t", ESC]),
    ("race", "start\nhelper helper\nhelper\n", [],
     ["/helper\rl/helpe\r", "n", "i", ESC, "N", "iX", ESC, "u", "n"]),
]


def run(exe, reference, case):
    name, content, options, steps = case
    with first_launch(exe, reference, name=name + ".txt", content=content, options=options) as (ed, _):
        return capture(ed, steps, menu_grid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    failed = total = 0
    for case in CASES:
        expected = run(args.red.resolve(), True, case)
        actual = run(BINARY, False, case)
        for step, old, new in zip(case[-1], expected, actual, strict=True):
            total += 1
            diff = difference(old, new)
            if diff:
                failed += 1
                print(f"{case[0]} {step!r} {diff}")
    print(f"{total-failed}/{total} completion screens matched.")
    if failed:
        raise SystemExit(1)
