"""Match visible positions and reported columns after movement and mouse clicks."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference
from welcome import BINARY, first_launch

CASES = [
    ("center.txt", "".join(f"line {i}\n" for i in range(45)), [],
     [(35, 14), "15j", "zz", "12j", "zz", "G", "zz", "gg", "zz"]),
    ("pan.txt", "abcdefghijklmnopqrstuvwxyz" * 4 + "\nshort\n", ["wrap=false"],
     [(32, 13), "26l", "l", "l", "5l", "h", "zs", "zl", "zH", "ze", "zh", "zL", "$", "35h", "0"]),
    ("offset.txt", "abcdefghijklmnopqrstuvwxyz" * 4 + "\nshort\n",
     ["wrap=false", "sidescroll=4", "sidescrolloff=3"],
     [(32, 13), "24l", "l", "l", "5l", "h", "zs", "zl", "zH", "ze", "zh", "zL", "$", "35h", "0"]),
    ("identity.txt", "abcdefghijklmnopqrstuvwxyz" * 4 + "\nshort\n", [],
     [(32, 13), "26l", "zl", "ze", "zs", "zH", "zL", "$"]),
    ("wrap.rs", "    let text = " + "a" * 51 + ";\nnext\n", [],
     [(34, 15), "g$", "l", "g0", "g^", "gj", "gk", "\x1b[<0;6;2M\x1b[<0;6;2m",
      "\x1b[<0;15;2M\x1b[<0;15;2m", "i!", "\x1b", "u", (96, 26)]),
    ("plain.rs", "    let text = " + "a" * 51 + ";\nnext\n", ["breakindent=false"],
     [(34, 15), "g$", "l", "g0", "gj", "gk", "\x1b[<0;6;2M\x1b[<0;6;2m"]),
    ("tabs.rs", "\t\t" + "c" * 56 + ";\nnext\n", ["vartabstop=[3,5,2]"],
     [(28, 16), "g$", "l", "g0", "gj", "gk", "\x1b[<0;5;2M\x1b[<0;5;2m", (50, 24)]),
    ("wide-indent.txt", "\u3000  " + "éλ👋" * 15 + "\nnext\n", [],
     [(36, 16), "g$", "l", "g0", "gj", "gk", "\x1b[<0;5;2M\x1b[<0;5;2m"]),
    ("short.txt", "             " + "word " * 16 + "\n", [],
     [(23, 13), "g$", "l", "g0", "gj", "gk"]),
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
