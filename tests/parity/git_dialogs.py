"""Compare editor-owned Git dialogs, the resulting bytes and local worktrees."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, ESC, OPEN, first_launch, git, settle
from terminal_views import difference, grid, styled_cells

ENTER, DOWN, LEFT = "\r", "\x0e", "\x1b[D"
ORIGINAL = b"one\ntwo\nthree\n"
EDITED = b"one\nA\nB\ntwo\nthree\n"
PATH = "trees/demo"
WORKTREE = [OPEN, "w", DOWN, ENTER]
CHOOSE = [*WORKTREE, PATH, ENTER]
RESET = [":e tracked.rs\r", "j", ":GitHunkReset\r"]
CASES = {
    "reset-cancel": [*RESET, ESC],
    "reset-default": [*RESET, ENTER],
    "reset": [*RESET, "y"],
    "discard-cancel": [OPEN, "x", ESC],
    "discard-default": [OPEN, "x", ENTER],
    "discard-no": [OPEN, "x", "n"],
    "discard": [OPEN, "x", LEFT, ENTER],
    "hunk-cancel": [OPEN, "\t", "X", ESC],
    "hunk": [OPEN, "\t", "X", "y"],
    "range": [OPEN, "\t", "v", "j", "x", "y"],
    "line-rejected": [OPEN, "\t", "x", "y"],
    "next-line-rejected": [OPEN, "\t", "j", "x", "y"],
    "path-cancel": [*WORKTREE, PATH, ESC],
    "path-empty": [*WORKTREE, ENTER],
    "head-cancel": [*CHOOSE, DOWN, DOWN, ENTER],
    "branch-cancel": [*CHOOSE, ENTER, "topic/new", ESC],
    "new-branch": [*CHOOSE, ENTER, "topic/new", ENTER],
    "detached": [*CHOOSE, DOWN, ENTER],
    "path-spaces": [*WORKTREE, "trees/two words", ENTER, DOWN, ENTER],
}
DISCARD = {"discard", "hunk", "range", "reset"}
CREATED = {"new-branch", "detached", "path-spaces"}


def prepare(root, env):
    git(root, env, "init", "-qb", "main")
    (root / ".git/info/exclude").write_text("/config/\n/state/\n/cache/\n/data/\n/trees/\n")
    (root / "tracked.rs").write_bytes(ORIGINAL)
    stamp = dict(env, GIT_AUTHOR_DATE="2020-02-01T10:00:00+0000", GIT_COMMITTER_DATE="2020-02-01T10:00:00+0000")
    git(root, stamp, "add", "tracked.rs", "demo.txt")
    git(root, stamp, "commit", "-qm", "Initial")
    (root / "tracked.rs").write_bytes(EDITED)


def check_worktrees(home, env, case, head):
    # Use the parent repository for inspection. All worktrees and data
    # stay inside this one disposable repository, with no remotes.
    listing = git(home, env, "worktree", "list", "--porcelain", "-z")
    records = [row.split(b"\0") for row in listing.rstrip(b"\0").split(b"\0\0")]
    assert len(records) == 1 + int(case in CREATED), (case, records)
    assert records[0][2] == b"branch refs/heads/main"
    branches = git(home, env, "branch", "--format=%(refname)").splitlines()
    expected = [b"refs/heads/main"]
    if case == "new-branch":
        expected.append(b"refs/heads/topic/new")
    assert branches == expected, (case, branches)
    if case in CREATED:
        folder = home / ("trees/two words" if case == "path-spaces" else PATH)
        mode = b"branch refs/heads/topic/new" if case == "new-branch" else b"detached"
        assert records[1] == [b"worktree " + bytes(folder), b"HEAD " + head, mode], records
        assert (folder / "tracked.rs").read_bytes() == ORIGINAL
        assert (folder / "demo.txt").read_bytes() == b"untouched\n"
    else:
        assert not (home / "trees").exists()
    return listing


def run(exe, reference, home, case):
    frames = []
    with first_launch(exe, reference, home=home, prepare=prepare, enable_plugins=("git",),
                      options=["key_hints.enabled=false"]) as (ed, _):
        path = home / "tracked.rs"
        head = git(home, ed.env, "rev-parse", "HEAD").strip()
        index = git(home, ed.env, "ls-files", "--stage", "-z")
        ed.send("q", frame=False)
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        steps = CASES[case]
        for i, step in enumerate(steps):
            ed.send(step, frame=False)
            last = i == len(steps) - 1
            if step == OPEN:
                ed.sees("Hunk 1 of 1")
            elif step == RESET[0]:
                ed.wait(lambda: "tracked.rs" in ed.lines.get(ed.rows - 1, "") and ed.lines.get(2, "").startswith("+"))
            elif step == RESET[-1]:
                ed.sees("[ Reset hunk ]")
                ed.sees("[ Cancel ]")
                ed.sees("This cannot be undone by Red.")
            elif step in ("x", "X"):
                ed.sees("[ Discard change")
                ed.sees("[ Cancel ]")
                ed.sees("tracked.rs")
            elif step == "w":
                ed.sees("Worktree")
                ed.sees("Add")
            elif i == 3 and steps[:4] == WORKTREE:
                ed.sees("Worktree path")
            elif i == 5 and case in CREATED | {"head-cancel", "branch-cancel"}:
                ed.sees("New worktree")
                ed.sees("Detached HEAD")
            elif i == 6 and case in ("new-branch", "branch-cancel"):
                ed.sees("New branch name")
            elif last and case in CREATED:
                ed.sees("Worktrees updated")
            elif last and case in DISCARD:
                # Git may replace the worktree file mid-command. Wait for
                # the refreshed view before checking its exact final bytes.
                if case == "reset":
                    ed.wait(lambda: " Reset hunk " not in ed.screen and "three" in ed.screen and " 2 A" not in ed.screen)
                else:
                    ed.sees("Working tree clean")
            elif last and case.endswith("-rejected"):
                ed.sees("Git rejected the selected patch")
            settle(ed, 0.45 if step == OPEN or last else 0.18)
            assert path.read_bytes() == (ORIGINAL if last and case in DISCARD else EDITED), (case, i)
            assert git(home, ed.env, "ls-files", "--stage", "-z") == index
            assert git(home, ed.env, "rev-parse", "HEAD").strip() == head
            if not last:
                assert not (home / "trees").exists(), (case, i)
            frames.append((*grid(ed), styled_cells(ed)))
        return frames, check_worktrees(home, ed.env, case, head), index, path.read_bytes()


def compare(red, cases):
    total = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-git-ui-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            left, *before = run(red, True, home, case)
            home.rename(home.with_name("rust"))
            right, *after = run(BINARY, False, home, case)
            assert before == after, case
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failed += 1
    print(f"{total - failed}/{total} styled Git dialog screens, {len(cases)} working trees and indexes checked.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
