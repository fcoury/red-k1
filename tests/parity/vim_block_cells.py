"""Compare Vim block operations and the cells that should be selected before editing."""

import argparse
from pathlib import Path
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_blocks import BLOCK, OPERATIONS
from vim_objects import TEXT, compare

TAB = "\tword\nabcdefgh\nijklmno\n"
MIDDLE = "abcdefgh\n\tword\nijklmnop\n"
WIDE = "abcdef\nx🌊y雪z\nghijkl\n"
PLAIN = (b"", b"216;216;222", b"16;16;20")
SELECTED = (b"", b"217;217;223", b"95;95;103")
CARET = b"241;156;158"


def check_cells(original, actual, bounds):
    """Only the selection colors may change. The rendered caret stays in place."""
    first, last, left, right = bounds
    assert original[:3] == actual[:3] and "V-BLOCK" in original[0][-2]
    column = 0
    changed = False
    for a, b in zip(original[3], actual[3], strict=True):
        y, x, ch = a[:3]
        assert a[:3] == b[:3]
        if not (first <= y <= last and 4 <= x < len(original[0][y - 1])):
            assert a == b, (a, b)
            continue
        # The four-cell gutter precedes expanded tabs. These fixtures
        # use single wide characters and combining accents.
        if x == 4:
            column = 0
        if not unicodedata.combining(ch):
            start = column
            column += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        inside = start < right and column > left
        if a[5] == CARET:
            assert a == b and inside, (a, b, bounds)
        else:
            assert a[3:] in (PLAIN, SELECTED), a
            assert b[3:] == (SELECTED if inside else PLAIN), (a, b, bounds)
        changed |= a != b
    return changed


# Bounds are one-based first and last rows, then zero-based half-open
# columns. Specify them independently of the editor's motion resolver.
EXAMPLES = {
    "tab-top": (TAB, [BLOCK, "j"], {1: (1, 2, 0, 4)}),
    "tab-bottom": (TAB, ["j", BLOCK, "k"], {2: (1, 2, 0, 4)}),
    "tab-through": (TAB, [BLOCK, "2j"], {1: (1, 3, 0, 4)}),
    "tab-up": (TEXT, ["G", BLOCK, "k", "k"], {2: (2, 3, 0, 4), 3: (1, 3, 0, 4)}),
    "tab-corner": (TAB, ["j", "l", BLOCK, "k"], {3: (1, 2, 0, 4)}),
    "tab-right": (TAB, [BLOCK, "l", "j"], {2: (1, 2, 0, 5)}),
    "tab-across": (MIDDLE, ["l", BLOCK, "l", "2j"], {3: (1, 3, 1, 3)}),
    "wide": (TEXT, ["l", BLOCK, "2l", "j"], {3: (1, 2, 1, 5)}),
    "wide-reverse": (TEXT, ["j4l", BLOCK, "k", "h"], {2: (1, 2, 4, 5), 3: (1, 2, 3, 5)}),
    "wide-left": (TEXT, ["j2l", BLOCK, "k", "l"], {2: (1, 2, 1, 3), 3: (1, 2, 2, 4)}),
    "wide-right": (WIDE, [BLOCK, "l", "2j"], {2: (1, 3, 0, 2)}),
    "wide-both": (WIDE, ["2l", BLOCK, "2l", "2j"], {3: (1, 3, 2, 5)}),
    "wide-anchor": (WIDE, ["jl", BLOCK, "j"], {2: (2, 3, 1, 3)}),
    "wide-cursor": (WIDE, ["l", BLOCK, "j"], {2: (1, 2, 1, 3)}),
    "tab-2": (TAB, [BLOCK, "j"], {1: (1, 2, 0, 2)}),
    "tab-8": (TAB, [BLOCK, "j"], {1: (1, 2, 0, 8)}),
    "tab-variable": ("\t\tword\nabcdefghij\n", ["l", BLOCK, "j"], {2: (1, 2, 3, 8)}),
}
CASES = {}
BOUNDS = {}
for name, (source, steps, bounds) in EXAMPLES.items():
    key = "x" if name in ("tab-through", "wide") else "d"
    CASES[name] = source, [*steps, key]
    BOUNDS[name] = bounds

ACTIONS = {**OPERATIONS, "replace": ["rZ"], "wide": ["r雪"], "upper": ["U"]}
for label, source, steps, bounds in (
    ("through-tab", MIDDLE, ["2l", BLOCK, "2j"], {2: (1, 3, 2, 3)}),
    ("through-wide", WIDE, ["2l", BLOCK, "2j"], {2: (1, 3, 2, 3)}),
    ("unicode", TEXT, ["l", BLOCK, "2l", "j"], {3: (1, 2, 1, 5)}),
    ("tab-anchor", TAB, [BLOCK, "2j"], {1: (1, 3, 0, 4)}),
    ("partial-tab-right", MIDDLE, [BLOCK, "2j", "l"], {1: (1, 3, 0, 1), 2: (1, 3, 0, 2)}),
    ("left-wide", WIDE, ["2l", BLOCK, "l", "2j"], {3: (1, 3, 2, 4)}),
    ("right-tab", "xx\tfg\n0123456789\nijklmnop\n", ["2l", BLOCK, "2j"], {2: (1, 3, 2, 4)}),
    ("right-wide", "x🌊βbc\n012345678\nxxxxxxx\n", ["l", BLOCK, "2j"], {2: (1, 3, 1, 3)}),
):
    for action, keys in ACTIONS.items():
        name = f"{label}-{action}"
        CASES[name] = source, [*steps, *keys]
        BOUNDS[name] = bounds


# These start with an existing register. Paste must replace one range
# per row rather than the contiguous bytes between opposite corners.
PASTE = "cat one\nDOG two\nabcdE\nABCDE\n12345\nlast\n"
PASTE_TAB = PASTE.replace("ABCDE", "\tword")
PASTE_LONG = PASTE.replace("abcdE", "bird\nabcdE").removesuffix("last\n")
PAIR = [BLOCK, "l", "j", "y"]
for label, source, yank, target in (
    ("word", PASTE, ["yiw"], ["2j", "l", BLOCK, "l", "2j"]),
    ("count", PASTE, ["yiw"], ["2j", "l", BLOCK, "l", "2j", "2"]),
    ("two", PASTE, PAIR, ["2j", "l", BLOCK, "l", "2j"]),
    ("wide", PASTE.replace("ABCDE", "x🌊yz"), ["yiw"], ["2j", "2l", BLOCK, "2j"]),
    ("tab", PASTE_TAB, ["yiw"], ["2j", "2l", BLOCK, "2j"]),
    ("tabblock", PASTE_TAB, PAIR, ["2j", "2l", BLOCK, "2j"]),
    ("short", PASTE.replace("ABCDE", "X").removesuffix("last\n"), PAIR, ["2j", "2l", BLOCK, "2j"]),
    ("three", PASTE_LONG, [BLOCK, "l", "2j", "y"], ["3j", "2l", BLOCK, "j"]),
    ("past", PASTE_LONG.rstrip(), [BLOCK, "l", "2j", "y"], ["4j", "2l", BLOCK, "j"]),
    ("one", PASTE, [BLOCK, "l", "y"], ["2j", "l", BLOCK, "2j"]),
):
    for key in ("p", "P"):
        name = f"put-{label}-{key}"
        steps = [*yank, *target, key]
        CASES[name] = source, steps
        BOUNDS[name] = {len(steps) - 2: (3, 5, 2, 3)} if label in ("tab", "wide", "tabblock") else {}


def correction(name, step, old, new):
    bounds = BOUNDS[name].get(step)
    return bounds is not None and check_cells(old, new, bounds)


def launch(name):
    if name == "tab-variable":
        return {"overrides": ["vartabstop=[3,5,2]"]}
    if name in ("tab-2", "tab-8"):
        return {"overrides": [f"tabstop={name[-1]}"]}
    return {}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES, launch=launch,
            correction=correction, correction_label="block highlights (#550)")
