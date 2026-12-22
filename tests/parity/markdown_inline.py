"""Check the styled, projected Markdown row in each shared editor."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle
from welcome import first_launch

TEXT = "Opening\n\nText **bold** and *italic*, [link](local.txt) and `inline`.\n\nNext **雪** and _two_.\n\nLast\n"
THEMES = ["red", "red-light", "ayu-dark", "ayu-light", "atom-one-dark", "atom-one-light"]
WALK = ["q", "2j", "2j", "G", "gg", (40, 12), (78, 24)]
CASES = {name: WALK for name in THEMES}


def run(exe, reference, name, steps=None):
    options = [f"theme={name}.json", "key_hints.enabled=false", "wrap=true"]
    with first_launch(exe, reference, name="guide.md", content=TEXT, options=options) as (ed, _):
        frames = []
        for step in steps or CASES[name]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            if step == "q":
                ed.sees("Opening")
            settle(ed, 0.18)
            frames.append(frame(ed))
        return frames


def compare(red, names, steps=None):
    total = failed = 0
    for name in names:
        expected = run(red, True, name, steps)
        actual = run(BINARY, False, name, steps)
        for i, (before, after) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if reason := difference(before, after):
                print(name, i, reason)
                failed += 1
    print(f"{total-failed}/{total} styled inline Markdown frames.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--all-themes", action="store_true", help="Compare active and inactive inline rows across bundled themes")
    args = parser.parse_args()
    if args.all_themes:
        themes = Path(__file__).resolve().parents[2] / "runtime/themes"
        compare(args.red.resolve(), args.cases or sorted(p.stem for p in themes.glob("*.json")), ["q", "2j"])
    else:
        compare(args.red.resolve(), args.cases or CASES)
