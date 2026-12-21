"""Compare the two matching brackets on active and inactive lines for each theme."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, styled_cells
from welcome import BINARY, first_launch

THEMES = Path(__file__).resolve().parents[2] / "runtime/themes"
CASES = {p.stem: p for p in sorted(THEMES.glob("*.json"))}


def brackets(editor):
    cells = [cell for cell in styled_cells(editor) if cell[0] <= 3 and cell[2] in "()"]
    assert len(cells) == 4, cells
    assert sum(b"4;" in cell[3] for cell in cells) == 1, cells
    return cells


def run(exe, reference, theme):
    with first_launch(exe, reference, content="(one)\n(\n)\n", options=[f"theme={theme}.json"]) as (ed, _):
        return capture(ed, ["0", "j"], brackets)


def compare(red, themes):
    frames = failed = 0
    for theme in themes:
        assert theme in CASES
        before = run(red, True, theme)
        after = run(BINARY, False, theme)
        for i, (expected, actual) in enumerate(zip(before, after, strict=True)):
            frames += 1
            if expected != actual:
                failed += 1
                print(theme, "same line" if i == 0 else "other line")
                for a, b in zip(expected, actual):
                    if a != b:
                        print("  Red", a, "K1", b)
    print(f"{frames-failed}/{frames} styled bracket comparisons matched.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("themes", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.themes or CASES)
