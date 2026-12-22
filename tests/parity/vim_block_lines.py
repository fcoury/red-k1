"""Paste linewise registers over Visual Block. Check saves and single-step undo."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_block_cells import BLOCK, PASTE, PASTE_TAB, check_cells
from vim_objects import compare

CASES = {}
BOUNDS = {}
for label, source, yank, target, bounds in (
    ("plain", PASTE, ["yy"], ["2j", "l", BLOCK, "l", "2j"], {}),
    ("count", PASTE, ["yy"], ["2j", "l", BLOCK, "l", "2j", "2"], {}),
    ("multi", PASTE, ["2yy"], ["2j", "l", BLOCK, "l", "2j"], {}),
    ("end", PASTE.rstrip(), ["yy"], ["G", BLOCK, "2l", "k"], {}),
    ("last", PASTE, ["yy"], ["G", BLOCK, "2l", "k"], {}),
    ("short", PASTE.replace("ABCDE", "X"), ["yy"], ["2j", "2l", BLOCK, "2j"], {}),
    ("edge", PASTE.replace("ABCDE", ""), ["yy"], ["2j", BLOCK, "2j"], {}),
    ("single", PASTE, ["yy"], ["2j", BLOCK], {}),
    ("whole", PASTE_TAB, ["yy"], ["2j", BLOCK, "3l", "2j"], {4: (3, 5, 0, 4)}),
    ("partial", PASTE_TAB, ["yy"], ["2j", "2l", BLOCK, "2j"], {4: (3, 5, 2, 3)}),
    ("left", PASTE_TAB, ["yy"], ["2j", BLOCK, "2j"], {3: (3, 5, 0, 1)}),
    ("partial-wide", PASTE.replace("ABCDE", "x🌊yz"), ["yy"], ["2j", "2l", BLOCK, "2j"], {4: (3, 5, 2, 3)}),
    ("blank-yank", PASTE.replace("cat one", ""), ["yy"], ["2j", "2l", BLOCK, "2j"], {}),
    ("reverse", PASTE, ["yy"], ["4j", "2l", BLOCK, "h", "2k"], {}),
    ("spaces", PASTE_TAB.replace("\t", "    "), ["yy"], ["2j", "2l", BLOCK, "2j"], {}),
    ("crlf", PASTE.replace("\n", "\r\n"), ["yy"], ["2j", "2l", BLOCK, "2j"], {}),
    ("crlf-end", PASTE.rstrip().replace("\n", "\r\n"), ["yy"], ["G", BLOCK, "l", "k"], {}),
    ("greek", PASTE.replace("cat one", "猫 🔥").replace("ABCDE", "ασδεζ"), ["yy"], ["2j", "2l", BLOCK, "2j"], {}),
):
    for op in ("p", "P"):
        key = f"{label}-{op}"
        CASES[key] = source, [*yank, *target, op]
        BOUNDS[key] = bounds


# A line inserted above the block must not absorb the first row's
# padding. An unterminated last line keeps the entire CRLF before it.
EXPECTED = {
    "partial-P": (
        b"cat one\nDOG two\ncat one\nabdE\nword\n1245\nlast\n",
        b"cat one\nDOG two\ncat one\nabdE\n   word\n1245\nlast\n",
    ),
    "left-P": (
        b"cat one\nDOG two\ncat one\nbcdE\nword\n2345\nlast\n",
        b"cat one\nDOG two\ncat one\nbcdE\n   word\n2345\nlast\n",
    ),
    "partial-wide-P": (
        b"cat one\nDOG two\ncat one\nabdE\nxyz\n1245\nlast\n",
        b"cat one\nDOG two\ncat one\nabdE\nx yz\n1245\nlast\n",
    ),
    "crlf-end-p": (
        b"cat one\r\nDOG two\r\nabcdE\r\nABCDE\r\n345\r\nst\ncat one\r",
        b"cat one\r\nDOG two\r\nabcdE\r\nABCDE\r\n345\r\nst\r\ncat one",
    ),
}


def correction(name, step, old, new):
    if bounds := BOUNDS[name].get(step):
        return check_cells(old, new, bounds)
    paste = len(CASES[name][1]) - 1
    if old == new or name not in EXPECTED or not name.endswith("-P") or step not in (paste, paste + 1):
        return False
    # Apart from the corrected fifth row and save length, check every
    # character, both cursors and every foreground, background and face.
    before, after = EXPECTED[name]
    want = old[0].copy()
    assert want[4] == "  5 " + before.splitlines()[4].decode()
    want[4] = "  5 " + after.splitlines()[4].decode()
    if step > paste:
        assert want[-1].endswith(f", {len(before)}B written")
        want[-1] = want[-1].removesuffix(f"{len(before)}B written") + f"{len(after)}B written"
    assert want == new[0] and old[1:3] == new[1:3], (name, old[:3], new[:3])
    for left, right in zip(old[3], new[3], strict=True):
        assert left[:2] == right[:2] and left[3:] == right[3:], (name, left, right)
        if left[2] != right[2]:
            y, x = left[:2]
            assert y in (5, len(want)) and right[2] == want[y - 1].ljust(x + 1)[x]
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--strict", action="store_true", help="Require identical cells and bytes.")
    args = parser.parse_args()
    compare(
        args.red.resolve(), args.cases or CASES, CASES,
        correction=None if args.strict else correction,
        correction_label="block selection or padding screens",
        expected_edits=None if args.strict else EXPECTED,
    )
