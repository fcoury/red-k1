"""Page through and filter the live F1 reference in both editors."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

ESC, HELP, PAGE = "\x1b", "\x1bOP", "\x1b[6~"
FILTER = ["/composer", " insert", ESC, "/completions", "\r", "\r", ESC, "/picker", ESC,
          "/text panel", " scrollback", ESC, "/find in files", ESC, "/prompt", ESC]
CASES = {
    "page-keys": ("", 87, 23, ["\x04", "\x15", "\x1b[F", "\x1b[H", "reset", "\x15", ESC, HELP]),
    "wrapped-click": ("", 46, 19, ["\t", PAGE, "\x1b[<0;8;10M\x1b[<0;8;10m", "\x1b[<65;8;11M", HELP]),
    "no-matches": ("", 65, 21, ["/abcdefnonexistent", "\r", ESC, HELP]),
    "normal": ("", 120, 31, ["\t", *([PAGE] * 22), "\t", PAGE, HELP]),
    "search": ("", 108, 34, ["\t", *FILTER, HELP]),
    "insert": ("i", 101, 33, ["\t", "/insert", ESC, "\t", HELP, ESC]),
    "visual": ("v", 81, 25, ["\t", "/visual", ESC, "\t", HELP, ESC]),
    "picker": (":ProjectSearch\r", 124, 34, ["\t", *FILTER, "\t", HELP, ESC]),
    "narrow": ("", 65, 21, ["\t", PAGE, PAGE, "/command", ESC, "\t", HELP]),
    "picker-pages": (":ProjectSearch\r", 129, 35, ["\t", *([PAGE] * 23), HELP, ESC]),
}


def run(binary, reference, home, case):
    launch, cols, rows, steps = CASES[case]

    def prepare(root, env):
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        (cfg / "config.toml").touch()

    frames = []
    with first_launch(binary, reference, home=home, expect_welcome=False, prepare=prepare) as (ed, _):
        ed.sees("untouched")
        ed.resize(cols, rows)
        settle(ed, 0.15)
        if launch:
            ed.send(launch, frame=False)
            if launch.startswith(":"):
                ed.sees("Find in Files")
            settle(ed, 0.1)
        for i, key in enumerate([HELP, *steps]):
            ed.send(key, frame=False)
            if i == 0:
                ed.sees("Keyboard shortcuts")
            settle(ed, 0.085)
            frames.append((*grid(ed), styled_cells(ed)))
    return frames


def compare(red, cases):
    total = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-keys-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            before = run(red, True, home, case)
            home.rename(home.with_name("reference"))
            after = run(BINARY, False, home, case)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                total += 1
                if why := difference(a, b):
                    failed += 1
                    print(f"{case} {i + 1} {why}")
    print(f"{total - failed}/{total} styled keyboard help screens matched.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
