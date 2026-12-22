"""Compare every key of structural motions and swaps, including the undo tree."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases
from vim_structure import CASES, launch

SPECIAL = {"\x1b": "<Esc>", "\x0f": "<C-o>", "\t": "<C-i>", "\r": "<Enter>", "\x12": "<C-r>"}


def cases(names):
    result = []
    for name in names:
        settings = launch(name)
        if settings["overrides"]:
            # The live comparison applies explicit settings to both processes.
            continue
        source, steps, *_ = CASES[name]
        keys = [SPECIAL.get(key, key) for step in steps for key in step]
        result.append(dict(id=f"syntax-{name}", file=settings["filename"], initial=source, keys=keys))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    selected = cases(args.names or CASES)
    if not selected:
        parser.error("No default-binding test cases selected")
    compare_cases(args.oracle.resolve(), args.report, selected)
