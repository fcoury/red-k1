"""Compare live Vim adjustments, the saved bytes and one-step undo."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import compare

INC, DEC, BLOCK = "\x01", "\x18", "\x16"
LINES = "x 009 3\nsome\n0b001\n7\n8\n9"
EDGES = "x-1234\nx-1234\nx-1234"
RADIX = "0x10\n0X10\n0b100\n-009\n100\n0x0"
CONFIGURED = "0123\n045\n08\n"
CASES = {
    "normal": ("é -009 99\nempty\n0x0F 5", ["10", INC], "é 001 99\nempty\n0x0F 5"),
    "hex-value": ("é -009 99\nempty\n0x0F 5", ["G", "3l", DEC], "é -009 99\nempty\n0x0E 5"),
    "reverse": (RADIX, ["G", "V", "gg", DEC], "0x0f\n0X0F\n0b011\n-010\n99\n0xffffffffffffffff"),
    "progress": (LINES, ["V", "j", "j", "2", "g", INC], "x 011 3\nsome\n0b101\n7\n8\n9"),
    "character": (EDGES, ["2l", "v", "l", INC], "x-1334\nx-1234\nx-1234"),
    "block": (EDGES, ["2l", BLOCK, "l", "2j", "g", DEC], "x-1134\nx-1034\nx-934"),
    "negative-zero": ("-000", [INC], "001"),
    "preceding": ("8 7 6\n", ["l", DEC], "8 6 6\n"),
    "no-number": ("nothing here\n", [INC], "nothing here\n"),
    "unselected": ("abc1\n", ["v", "l", INC], "abc1\n"),
    "unicode": ("λ 👋 008\nπ é 009\n", ["V", "j", "g", INC], "λ 👋 009\nπ é 011\n"),
    "crlf": ("x001\r\nx002\r\nx003\r\n", ["V", "2j", "g", INC], "x002\r\nx004\r\nx006\r\n"),
    "right-edge": ("9x9\n", ["$", INC], "9x10\n"),
    "prefix-case": ("0X09 5\n", ["l", INC], "0X0A 5\n"),
    "hex-case": ("0xFf\n", ["3l", DEC], "0xfe\n"),
    "max": ("18446744073709551615", [INC], "-18446744073709551615"),
    "min": ("-18446744073709551615", [DEC], "18446744073709551615"),
    "over": ("18446744073709551617", [DEC], "18446744073709551614"),
    "binary": ("0B0\n", [DEC], "0B" + "1" * 64 + "\n"),
    "remap-key": (CONFIGURED, [INC], CONFIGURED),
    "remap-delta": (CONFIGURED, ["Q"], "0116\n045\n08\n"),
    "remap-count": (CONFIGURED, ["4", "Q"], "0119\n045\n08\n"),
    "remap-progress": (CONFIGURED, ["v", "G", "$", "Q"], "0126\n051\n17\n"),
}
UNCHANGED = {name for name, (before, _, after) in CASES.items() if before == after}


def prepare(root, env):
    for project in ("red", "red-k1"):
        folder = root / "config" / project
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.toml").write_text("""[keys.normal]
"Ctrl-a" = "MoveRight"
Q = { AdjustNumber = { delta = -7, progressive = false } }
[keys.visual]
Q = { AdjustNumber = { delta = 3, progressive = true } }
""")


def launch(name):
    return dict(prepare=prepare, welcome=False) if name.startswith("remap-") else {}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES, unchanged=UNCHANGED, launch=launch)
