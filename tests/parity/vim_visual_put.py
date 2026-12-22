"""Compare registers, caret, bytes and undo when pasting into a selection."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases
from vim_objects import compare

BLOCK = "\x16"
SOURCE = "dog 🐈\nfrog two\nroses are red\nviolets\nblue\ncloud\n"
CASES = {}
for reg, yank in (
    ("word", "yiw"), ("letters", "vly"), ("multiline", "vjly"),
    ("line", "yy"), ("lines", "2yy"), ("block", BLOCK + "jly"),
):
    for label, select in (
        ("one", "v"), ("word", "viw"), ("back", "3lv2h"), ("rows", "lvjl"),
        ("whole", "V"), ("two", "Vj"), ("count", "vll2"), ("two-lines", "V2"),
    ):
        for op in "pP":
            CASES[f"{reg}-{label}-{op}"] = (SOURCE, [yank, "3G0", select, op])

for tag, source in (
    ("eof", "dog\nlast"), ("spaces", "  dog \n  last\n"), ("wide", "𝔾ø雪\nabc\n"),
    ("end", "dog\nlast\n"), ("tab", "\t  dog\nlast\n"),
):
    for reg, yank in (("letters", "vly"), ("line", "yy")):
        for label, select in (("char", "vl"), ("line", "V")):
            for op in "pP":
                CASES[f"{tag}-{reg}-{label}-{op}"] = (source, [yank, "G0", select, op])

for label, source in (
    ("empty", "dog\n\n\nend\n"),
    ("wide-row", "é👋🐈\n🪐🐈aa\tb\nβλ\n"),
    ("crlf", "dog\r\nabra\r\ncadabra\r\n"),
):
    for reg, yank in (("letters", "vly"), ("line", "yy"), ("block", BLOCK + "jly")):
        for selection, at in (("chars", ["2G0", "vl"]), ("last", ["G0", "v"])):
            for op in "pP":
                CASES[f"{label}-{reg}-{selection}-{op}"] = (source, [yank, *at, op])


def histories(names):
    cases = []
    for name in names:
        text, inputs = CASES[name]
        keys = ["<C-v>" if ch == BLOCK else ch for ch in "".join(inputs)]
        cases.append(dict(id="put-" + name, initial=text, keys=keys + ["u", "<C-r>"]))
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--oracle", action="store_true", help="Use the per-key reference instead of live Red")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    names = args.cases or CASES
    if args.oracle:
        compare_cases(args.red.resolve(), args.report, histories(names))
    else:
        # These two cases replace two spaces with the same two spaces.
        unchanged = {"spaces-letters-char-p", "spaces-letters-char-P"}
        compare(args.red.resolve(), names, CASES, unchanged=unchanged)
