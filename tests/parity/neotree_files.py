"""Exercise the bundled NeoTree prompts and check both the visible result and the disk."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from file_operations import entries
from git_dashboard import git, settle
from neotree import ESC, OPEN, SOURCE, setup
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

ENTER = "\r"
TAB = "\t"
HELP = ESC + "OP"
CASES = {
    "create": ["a", "xyz", ".md", ENTER, "q"],
    "create-directory": ["A", "newdir", ENTER, "q"],
    "slash": ["a", "newdir/", ENTER, "q"],
    "subdirs": ["a", "some/new/path.md", ENTER, "q"],
    "brace": ["a", "tmp-{01..03}.py", ENTER, "q"],
    "existing": ["a", "main.rs", ENTER, "q"],
    "invalid": ["a", "../file.md", ENTER, "q"],
    "field-cancel": ["a", "ignore", ESC, "q"],
    "field-help": ["a", HELP, ESC, ESC, "q"],
    "field-paste": ["a", ESC + "[200~ new file.txt\r\nignored" + ESC + "[201~", ENTER, "q"],
    "field-narrow": [(45, 12), "a", "Z", ESC, "q"],
    "rename": ["k", "r", "xyz.md", ENTER, "q"],
    "basename": ["k", "b", "hello", ENTER, "q"],
    "rename-edit": ["k", "r", ESC + "[D", "\x7f", "\x01", "qq", ESC, "q"],
    "rename-same": ["k", "r", ENTER, "q"],
    "copy": ["k", "c", "docs/copy.txt", ENTER, "q"],
    "move": ["k", "m", "docs/moved.txt", ENTER, "q"],
    "copy-paste": ["k", "y", "g", "j", "p", "q"],
    "move-paste": ["k", "x", "g", "j", "p", "q"],
    "stat": ["i", "k", "i", "q"],
    "root": ["g", "r", "d", "q"],
    "cancel-default": ["k", "d", ENTER, "q"],
    "cancel-esc": ["k", "d", ESC, "q"],
    "cancel-no": ["k", "d", "n", "q"],
    "cancel-trash": ["k", "T", ESC, "q"],
    "cancel-paste": ["k", "d", ESC + "[200~y" + ESC + "[201~", ENTER, "q"],
    "confirm-help": ["k", "d", HELP, ESC, ESC, "q"],
    "confirm-narrow": [(45, 12), "k", "d", "h", ESC, "q"],
    "delete-y": ["k", "d", "y", "q"],
    "delete-vim": ["k", "d", "h", "l", TAB, ESC + "[Z", ENTER, "q"],
    "delete-cursor": ["k", "d", ESC + "[D", ENTER, "q"],
    "delete-selected": ["k", TAB, "k", TAB, "d", "y", "q"],
    "undo-empty": ["u", "U", "q"],
}


def snapshot(root):
    return {folder: entries(root / folder) for folder in ("src", "lib", "docs")}


def trial(binary, reference, home, case):
    frames = []
    options = ["key_hints.enabled=false", "completion.auto_trigger=false"]
    with first_launch(
        binary, reference, name="src/main.rs", content=SOURCE, home=home, options=options,
        prepare=lambda root, env: setup(root, env, case),
    ) as (ed, _):
        index = git(home, ed.env, "ls-files", "--stage", "-z")
        original = snapshot(home)
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        ed.send(OPEN, frame=False)
        ed.wait(lambda: " main.rs" in ed.screen and "" in ed.screen, timeout=8)
        settle(ed, 0.35)
        for step in CASES[case]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            # Removal reaches disk before the directory's Git status settles.
            if case.startswith("delete-") and step in (ENTER, "y"):
                ed.wait(lambda: any("src" in row[:30] and "✖" in row[:30]
                                    for row in ed.lines.values()), timeout=8)
            # A completed operation can publish several nested listings and Git badges.
            settle(ed, 0.75 if step in (ENTER, "y", "p") else 0.28)
            frames.append((*grid(ed), styled_cells(ed), snapshot(home)))
            assert (home / "src/main.rs").read_bytes() == SOURCE.encode()
        assert git(home, ed.env, "ls-files", "--stage", "-z") == index
        assert not (home / "file.md").exists()
        if case.startswith(("cancel-", "confirm-", "field-cancel")):
            assert all(frame[-1] == original for frame in frames)
        if case.startswith("delete-"):
            assert not (home / "src/a.txt").exists()
        if case in ("rename", "move", "copy"):
            target = {"rename": "src/xyz.md", "move": "docs/moved.txt", "copy": "docs/copy.txt"}[case]
            assert (home / target).read_bytes() == original["src"]["a.txt"][2]
        if case == "create":
            assert (home / "src/xyz.md").read_bytes() == b""
    return frames


def compare(red, cases):
    total = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-tree-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            expected = trial(red, True, home, case)
            home.rename(home.with_name("reference"))
            actual = trial(BINARY, False, home, case)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if a[-1] != b[-1]:
                    print(case, i, "files", a[-1], b[-1])
                    failed += 1
                if diff := difference(a[:-1], b[:-1]):
                    print(case, i, diff)
                    failed += 1
    print(f"Checked {total} styled screens and file snapshots in {len(cases)} workspaces, {failed} differences.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
