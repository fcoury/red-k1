"""Compare linewise paste positions and editing history in shared windows."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import compare

VERTICAL, HORIZONTAL, NEXT = ("\x17" + key for key in "vsw")
LINES = "".join(f"   row {i:03}\n" for i in range(1, 101))
TABS = "  αβγ\n\ttab line\nnormal\n"
CASES = {
    "yank-after": (TABS, ["yy", "p"]),
    "yank-before": (TABS, ["yy", "P"]),
    "yank-repeat": (TABS, ["2yy", "2p"]),
    "yank-middle": (TABS, ["3l", "yy", "p"]),
    "yank-tab": (TABS, ["j", "yy", "Gp"]),
    "yank-end": (TABS.rstrip(), ["yy", "G", "p"]),
    "yank-no-break": (TABS.rstrip(), ["j", "yy", "G", "p"]),
    "yank-first": (LINES, ["55G", "2l", "y3k", "p"]),
    "yank-last": (LINES, ["G", "y80%", "p"]),
    "change-after": (LINES, ["G", "d80%"]),
    "change-short": (LINES, ["G", "d20%"]),
    "change-middle": (LINES, ["25%", "v", "75%", "d"]),
    "change-middle-lines": (LINES, ["25%", "V", "75%", "d"]),
    "undo-high": (LINES, ["50%", "dd", "G"]),
    "undo-low": (LINES, ["50%", "dd", "gg"]),
}
for name, split in (("side", VERTICAL), ("stack", HORIZONTAL)):
    CASES.update({
        f"{name}-below": (LINES, ["25%", split, "75%", "dd"]),
        f"{name}-above": (LINES, ["75%", split, "25%", "dd"]),
        f"{name}-other": (LINES, ["25%", split, "75%", "dd", NEXT]),
        f"{name}-undo": (LINES, ["75%", split, "25%", "dd", NEXT]),
        f"{name}-paste": (LINES, ["20%", split, "yy", "G", "p"]),
        f"{name}-restore": (LINES, ["80%", split, "yy", "25%", "P", NEXT]),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES)
