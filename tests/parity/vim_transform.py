"""Compare Visual case changes and replacements with full screens, save and undo."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import ESC, compare

MIXED = "abCdefg\nhIJklmn\nopQrStU\n"
WORDS = "straße İSTANBUL\nÜber ΟΣΟΣ\nﬁlm λεύκα\n"
UNICODE = "a🌊ébc\nαβ\nlast\n"
BLOCK = "\x16"
CASES = {}
UNCHANGED = set()
for label, source, selection in (
    ("forward", MIXED, ["l", "v", "3l"]),
    ("backward", MIXED, ["j", "4l", "v", "3h"]),
    ("multi", MIXED, ["2l", "v", "j", "2l"]),
    ("lines", MIXED, ["j", "V", "k"]),
    ("block", MIXED, ["l", BLOCK, "2l", "2j"]),
    ("words", WORDS, ["V", "2j"]),
    ("clusters", UNICODE, ["l", "v", "j"]),
):
    for op in ("u", "U", "~", "gu", "gU", "g~", "rX", "r🌊"):
        name = f"{label}-{op}"
        CASES[name] = source, [*selection, op, ESC]
        if op.startswith("g") or name == "clusters-u":
            UNCHANGED.add(name)


CASES.update({
    "block-10001": ("mQ\n" * 10001, [BLOCK, "G", "U"], "MQ\n" * 10001),
    "crlf-replace": ("a🌊éc\r\nABC\r\n", ["l", "v", "j", "rZ"]),
    "crlf-ascii": ("abc\r\nXYZ\r\n", ["v", "j", "rZ"]),
    "crlf-back": ("abc\r\nDEF\r\nxyz\r\n", ["G", "v", "2k", "U"]),
    "crlf-blank": ("a\r\n\r\nXYZ\r\n", ["v", "2j", "rX"]),
    "lf-blank": ("a\n\nXYZ\n", ["v", "2j", "rX"]),
    "crlf-lines": ("  foo\r\n\r\n  bar\r\n", ["V", "2j", "rZ"]),
    "crlf-upper": ("  foo\r\n\r\n  bar\r\n", ["V", "2j", "U"]),
    "spaces-upper": ("  foo\n   \n  bar\n", ["V", "2j", "U"]),
    "spaces-lower": ("  FOO\n   \n  BAR\n", ["V", "2j", "u"]),
    "space-key": (MIXED, ["v", "j", "3l", "r "]),
    "expanding-block": ("xßz\nabc\nyﬁa", ["l", BLOCK, "2j", "U"]),
    "single-expand": ("ß İ hi\n", ["~"]),
    "count-toggle": ("aBcΔßİx\n", ["6~"]),
    "operator-word": ("straße stuff\n", ["gUiw"]),
    "operator-lower": ("İSTANBUL stuff\n", ["guiw"]),
})


# Recheck the exact edits in Red's tests/editing.rs with both live clients.
for keys, before, after in (
    ("~", "alpha", "Alpha"),
    ("gUiw", "alpha", "ALPHA"),
    ("guiw", "ALPHA", "alpha"),
    ("g~iw", "aLpHa", "AlPhA"),
    ("viwU", "alpha", "ALPHA"),
    ("viwu", "ALPHA", "alpha"),
    ("viw~", "aLpHa", "AlPhA"),
    ("viwrX", "alpha", "XXXXX"),
):
    CASES["word-" + keys] = before + " beta", [keys], after + " beta"

for keys, after in (
    ("vjrX", "XXXXX\nXeta"),
    ("VjrX", "XXXXX\nXXXX"),
    ("VjU", "ALPHA\nBETA"),
    ("<C-v>jlrX", "XXpha\nXXta"),
    ("<C-v>jlU", "ALpha\nBEta"),
):
    CASES["range-" + keys] = "alpha\nbeta\ngamma", [keys.replace("<C-v>", BLOCK)], after + "\ngamma"

for replacement in "dcyftFT":
    CASES["literal-" + replacement] = "abc", ["vlr", replacement], replacement * 2 + "c"

HELIX = {
    "helix-upper": (WORDS, ["%", "\x1b`"]),
    "helix-lower": (WORDS, ["%", "`"]),
    "helix-toggle": (WORDS, ["%", "~"]),
    "helix-range": (WORDS, ["%", "sß|İ|ﬁ\r", "~"]),
    "helix-range-upper": (WORDS, ["%", "sß|İ|ﬁ\r", "\x1b`"]),
    "helix-range-lower": (WORDS, ["%", "sß|İ|ﬁ\r", "`"]),
}
CASES.update(HELIX)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES, UNCHANGED, HELIX)
