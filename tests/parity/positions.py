"""Match visible positions and reported columns after movement and mouse clicks."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference
from welcome import BINARY, first_launch

CASES = [
    ("tabs.txt", "\t雪\tend\n\tAB\tghi\n", ["vartabstop=[3,5,2]"],
     ["3l", "j", "\x1b[<0;8;1M\x1b[<0;8;1m", "l", "0"]),
    ("wide.txt", "👋zxt\né👨‍👩‍👧‍👦!\n", [],
     ["l", "j", "l", "0", "k", "l", "h", "j", "l", "l", "0", "$"]),
]


def run(exe, reference, case):
    name, source, options, steps = case
    with first_launch(exe, reference, name=name, content=source, options=options) as (ed, _):
        return capture(ed, steps)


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
                print(f"{case[0]} {step!r} {diff}")
                failed += 1
    print(f"{total-failed}/{total} position screens matched.")
    if failed:
        raise SystemExit(1)
