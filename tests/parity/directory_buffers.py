"""Drive path buffers, directory keys and read-only edits through both session owners."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

ESC = "\x1b"
ENTER = "\r"
BACK = "\x0f"
PARENT = "-"
OPEN = "jj\r"


def click(x, y):
    return f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m"


CASES = {
    "basic": ["j", "j", ENTER, "jj", ENTER, BACK, PARENT, ":ls\r"],
    "down-up": [OPEN, PARENT, ENTER, "j", ENTER],
    "parent": [OPEN, "j", ENTER, "gg", ENTER],
    "escaped": [OPEN, OPEN, "j", BACK, PARENT],
    "controls": ["G", "gg", "/slash\r", "n", "N"],
    "mixed": [":bn\r", ":bp\r", OPEN, ":b#\r", ":ls\r"],
    "alias": [OPEN, ":edit aaa\r", ":b#\r", ":ls\r"],
    "relative": ["j", "j", ENTER, PARENT],
    "dot-file": [":e hello.txt\r", ":e .\r", ":e .\r", ":ls\r"],
    "edit": [":e .\r", "G", ":b#\r", BACK],
    "empty": [ENTER, "j", ENTER, "G"],
    "search": ["/hello\r", ENTER, BACK, "n", ":noh\r"],
    "ignored": ["G", "gg", "/hidden\r", ENTER, BACK],
    "symlink": ["jj", ENTER, "jj", ENTER, BACK, PARENT],
    "refresh": ["ADD", ENTER, "G", "ADD2", "R", "gg", ":e!\r"],
    "wide": [(135, 39), "G", "gg", "j"],
    "short": [(25, 7), (34, 6), (28, 5), (30, 4), (20, 10), (96, 26)],
    "compact": [(69, 14), (52, 12), (36, 10), (19, 9), (18, 9), (10, 9)],
    "ascii": [OPEN, PARENT, "j", "k"],
    "light": [OPEN, "j", ENTER],
    "relative-numbers": ["j", "j", ENTER, OPEN, BACK],
    "nord": ["j", "k", OPEN],
    "narrow": [(36, 8), "j", "j", ENTER, OPEN],
    "split": [":vsplit .\r", "j", "\x17w", ":only\r", ":ls\r"],
    "split-file": [":split hello.txt\r", "\x17w", "G", "\x17w", ":only\r"],
    "file-split": [":vs .\r", "jj", ENTER, "\x17w", ":only\r"],
    "mouse": [click(3, 2) * 2, click(3, 17) * 2, click(3, 7), click(3, 7),
              click(3, 6) * 2, click(3, 7) * 2, click(3, 7) * 2],
    "block-insert": ["i", ESC, "j", "a", ESC, "k", "o", ESC],
    "block-edit": ["x", ESC, "j", "u", ESC, "k", "p"],
    "block-write": [":w\r", ":w!\r", ":w copy.txt\r", ":w! forced.txt\r", ":file renamed\r", ":syntax rust\r"],
    "paste": ["\x1b[200~bad\nnews\x1b[201~", "j", ":w\r"],
    "hx": ["j", "j", ENTER, PARENT, "x", "d", ESC],
    "hx-insert": ["j", "i", "x", ESC, "k"],
    "scroll": [(62, 12), "G", "k", "gg", "\x06", "\x02", "20G"],
    "bars": [OPEN, "jj", ENTER, BACK],
}
OPTIONS = {
    "ascii": ["window_borders_ascii=true"], "relative-numbers": ["relative_line_numbers=true"],
    "light": ["theme=red-light.json"], "nord": ["theme=nord.json"],
    "hx": ["editing_model=helix"], "hx-insert": ["editing_model=helix"],

}


def setup(root, case):
    folder = root / "project"
    (folder / "aaa").mkdir()
    (folder / "aaa/two\nlines.txt").write_text("first\nsecond\n")
    (folder / ".hidden").write_text("hidden\n")
    (folder / "world.md").write_text("last\n")
    if case == "ignored":
        (folder / ".git").mkdir()
        (folder / ".ignore").write_text("ignored/\n")
        (folder / "ignored").mkdir()
    if case == "symlink":
        (folder / "A-link").symlink_to("aaa", target_is_directory=True)
        (folder / "orphan").symlink_to("absent")
    if case == "controls":
        for name in ("slash\\", "t\tab", "'quote'", '"double"', "🌊雪", "bell\x07", "bidi\u202e", "é"):
            (folder / name).touch()
    if case == "empty":
        (folder / "empty").mkdir()
    if case == "large":
        listing = folder / "large"
        listing.mkdir()
        for n in range(50001):
            (listing / f"file-{n:05}.txt").touch()
        (listing / "file-50000.txt").write_text("last file\n")
    if case == "scroll":
        for n in range(80):
            (folder / f"item{n:02}").touch()


def inventory(folder):
    return {p.relative_to(folder): (p.readlink() if p.is_symlink() else None if p.is_dir() else p.read_bytes())
            for p in folder.rglob("*")}


def run(exe, reference, home, case):
    args = ["--root", "project", "."]
    if case in ("edit", "file-split"):
        args[-1] = "hello.txt"
    if case in ("empty", "large"):
        args[-1] = case
    if case == "mixed":
        args.append("hello.txt")
    if case == "relative":
        args = ["project"]
    frames = []
    with first_launch(
        exe, reference, home=home, name="project/hello.txt", content="hello world\n",
        startup_args=args, options=["key_hints.enabled=false", *OPTIONS.get(case, [])],
        enable_plugins=("barbecue",) if case == "bars" else (),
        prepare=lambda root, env: setup(root, case),
    ) as (ed, _):
        folder = home / "project"
        before = inventory(folder)
        ed.send("q", frame=False)
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for step in ["", *CASES[case]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step in ("ADD", "ADD2"):
                (folder / step).write_bytes(b"new\n")
                before[Path(step)] = b"new\n"
            elif step:
                ed.send(step, frame=False)
            settle(ed, 0.32 if case == "bars" or not step else 0.14)
            if case == "large":
                if not step:
                    ed.sees("ITEMS 50001")
                elif step == ENTER:
                    ed.sees("last file")
                else:
                    ed.sees("file-50000.txt")
            else:
                assert inventory(folder) == before, (case, step, inventory(folder))
            frames.append((*grid(ed), styled_cells(ed)))
        if case == "large":
            assert inventory(folder) == before
    return frames


def compare(red, cases):
    count = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-dir-", dir="/tmp") as tmp:
            folder = Path(tmp).resolve()
            home = folder / "editor"
            expected = run(red, True, home, case)
            home.rename(folder / "reference")
            actual = run(BINARY, False, home, case)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failed += 1
    print(f"{count-failed}/{count} styled directory screens in {len(cases)} unchanged workspaces.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--large", action="store_true", help="Include a 50,001-entry directory")
    args = parser.parse_args()
    cases = args.cases or list(CASES)
    if args.large or "large" in cases:
        CASES["large"] = ["G", "R", ENTER]
        if "large" not in cases:
            cases.append("large")
    if not compare(args.red.resolve(), cases):
        raise SystemExit(1)
