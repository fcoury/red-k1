"""Compare Vim block edits, registers and undo on ragged rows."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import ESC, compare

BLOCK = "\x16"
PLAIN = "abcdef\n123456\nuvwxyz\n"
SHORT = "abcdef\n1\n\nmnopqr\n"
EDGES = "abcdef\n12\nxyz\nmn\nmnopqr\n"
CASES = {}
OPERATIONS = {
    "delete": ["d"], "change": ["c!", ESC], "insert": ["I!", ESC],
    "append": ["A!", ESC], "copy": ["y", "P"], "paste": ["y", "p"],
}
for label, source, steps in (
    ("plain", PLAIN, ["l", BLOCK, "2l", "2j"]),
    ("short", SHORT, ["2l", BLOCK, "2l", "3j"]),
    ("edge", EDGES, ["2l", BLOCK, "2l", "4j"]),
    ("up", EDGES, ["G", "4l", BLOCK, "2h", "4k"]),
    ("partial", EDGES, ["j", "l", BLOCK, "j", "2j", "3l"]),
    ("last", PLAIN.rstrip(), [BLOCK, "G", "2l"]),
    ("spaces", "  abc\n \n  xyz\n", ["2l", BLOCK, "2j"]),
):
    for action, keys in OPERATIONS.items():
        CASES[f"{label}-{action}"] = source, [*steps, *keys]

NUMBERED = "\n".join(f"abcd-{row:02d}" for row in range(40))
CASES.update({
    "scrolled-change": (NUMBERED, ["31G", BLOCK, "jl", "cX", ESC],
                        NUMBERED.replace("abcd-30", "Xcd-30").replace("abcd-31", "Xcd-31")),
    "block-insert-undo": ("impl\nfn\nColor\n}\n}", [BLOCK, "4j", "I ", ESC], " impl\n fn\n Color\n }\n }"),
    "block-change-all": ("abcd\nefgh\nijkl", [BLOCK, "jjl", "cX", ESC], "Xcd\nXgh\nXkl"),
    "yank-tail": (SHORT, ["2l", BLOCK, "2l", "3j", "y", "G", "p"]),
    "yank-twice": (SHORT, ["2l", BLOCK, "2l", "3j", "y", "2P"]),
    "edge-register": (EDGES, ["2l", BLOCK, "2l", "4j", "y", "G", "p"]),
    "change-first": (SHORT, ["2l", BLOCK, "3j", "c123", ESC]),
    "insert-emoji": (SHORT, ["2l", BLOCK, "3j", "I🌊", ESC]),
    "append-emoji": (SHORT, ["2l", BLOCK, "3j", "A🌊", ESC]),
})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES)
