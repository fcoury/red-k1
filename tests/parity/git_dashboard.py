"""Replay dashboard input against isolated Git indexes and compare the complete frames."""

import argparse
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

OPEN = " G"
ESC = "\x1b"
SOURCE = "fn main() {\n    fresh();\n}\n"
BASE = SOURCE.replace("fresh", "old")
NOTES = "# Notes\none\ntwo\n"
FILES = ("sample.rs", "notes.md", "zapped.txt", "new file.txt", "more/extra.rs")

CASES = {
    "base": [OPEN, "j", "j", "j", "\t", "q"],
    "direct": [":GitDashboard\r", "j", "j", "\t", "j", "q"],
    "one": [OPEN, "\t", "j", "q"],
    "clean": [OPEN, "q"],
    "outside": [OPEN, "q"],
    "empty": [OPEN, "q"],
    "wide": [(140, 34), OPEN, "j", "j", "j", "k", "\t", "j", "q"],
    "light": [OPEN, "jj", "\t", "j", "k", "q"],
    "last": [OPEN, "jjjjjj", "j", "\t", "j", "k", "q"],
    "stacked": [(78, 24), OPEN, "jj", "j", "k", "\t", "j", "q"],
    "tiny": [(48, 12), OPEN, "j", "j", "\t", "W", "q"],
    "keys": [OPEN, "/", "sam", "\r", "\t", "j", "k", "q"],
    "rapid": [OPEN, "jjjk", "jjjjj", "gg", "kjj", "q"],
    "diff": [OPEN, "jj", "\t", "M", "M", "j", "v", "j", ESC, "W", "H", "q"],
    "metadata": [OPEN, "jj", "\t", "gg", "M", "gg", "j", "j", "M", "q"],
    "help": [OPEN, "?", ESC, "q"],
    "disabled": [OPEN, ESC, ":GitDashboard\r", ESC],
    "ex": [":Git\r", ESC, ":GitStatus\r", ESC, ":GitStage\r", ":GitUnstage\r", ":GitDiff\r", ESC],
    "stage-file": [OPEN, "s", "u", "q"],
    "stage-change": [OPEN, "\t", "s", "u", "q"],
    "stage-added": [OPEN, "\t", "j", "s", "q"],
    "stage-both": [OPEN, "\t", "v", "j", "s", "q"],
    "stage-hunk": [OPEN, "\t", "S", "U", "q"],
    "stage-filter": [OPEN, "/", "sample", "\r", "s", "q"],
    "stage-noop": [OPEN, "u", "q"],
    "undo-staged": [OPEN, "u", "q"],
    "open-file": [OPEN, "jjj", "\r", ESC],
    "open-line": [OPEN, "jj", "\t", "j", "\r", ESC],
    "untracked": [OPEN, "jjjjjj", "s", "q"],
    "colon": [OPEN, ":", ESC, "q"],
    "collapse": [OPEN, "j", "\r", "\r", "q"],
    "reopen": [OPEN, "q", OPEN, "j", "q"],
}
STAGING = {k for k in CASES if k.startswith("stage-")} | {"undo-staged", "untracked"}


def git(root, env, *args):
    return subprocess.run(
        [
            "git",
            "--no-pager",
            "--no-optional-locks",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=local@example.invalid",
            *args,
        ],
        env=env,
        cwd=root,
        check=True,
        capture_output=True,
        timeout=10,
    ).stdout


def prepare(root, env, case):
    if case == "outside":
        return
    git(root, env, "init", "-q", "-b", "topic/demo")
    (root / ".git/info/exclude").write_text("/config/\n/cache/\n/state/\n/data/\n*.tmp\n")
    if case == "empty":
        return
    if case != "clean":
        (root / "sample.rs").write_text(BASE)
    (root / "notes.md").write_text(NOTES)
    (root / "zapped.txt").write_text("delete me\n")
    commit = dict(env, GIT_AUTHOR_DATE="2020-02-01T10:00:00+0000", GIT_COMMITTER_DATE="2020-02-01T10:00:00+0000")
    git(root, commit, "add", "sample.rs", "notes.md", "zapped.txt")
    git(root, commit, "commit", "-qm", "Initial import")
    if case == "clean":
        return
    (root / "sample.rs").write_text(SOURCE)
    if case == "one" or case.startswith("stage-"):
        return
    (root / "notes.md").write_text(NOTES.replace("two", "two new"))
    git(root, env, "add", "notes.md")
    (root / "zapped.txt").unlink()
    (root / "new file.txt").write_text("fresh file\n")
    (root / "more").mkdir()
    (root / "more/extra.rs").write_text("fn another() {}\n")


def working_files(root):
    return {name: (root / name).read_bytes() if (root / name).exists() else None for name in FILES}


def check_index(case, step, root, env):
    snapshot = git(root, env, "ls-files", "--stage", "-z")
    if case.startswith("stage-"):
        data = git(root, env, "show", ":sample.rs")
        if step in ("s", "S"):
            expected = {
                "stage-change": "fn main() {\n}\n",
                "stage-added": SOURCE.replace("    fresh", "    old();\n    fresh"),
            }.get(case, SOURCE)
            assert data == expected.encode(), (case, step, data)
        elif step == "u" and case in ("stage-file", "stage-noop"):
            assert data == BASE.encode(), data
    if case == "untracked" and step == "s":
        assert git(root, env, "show", ":new file.txt") == b"fresh file\n"
    if case == "undo-staged" and step == "u":
        assert git(root, env, "show", ":notes.md") == NOTES.encode()
    return snapshot


def settle(ed, delay):
    stop = time.monotonic() + delay
    while time.monotonic() < stop:
        ed.pump()
    assert ed.proc.poll() is None


def run(exe, reference, case):
    options = ["key_hints.enabled=false"]
    if case == "light":
        options.append("theme=red-light.json")

    def setup(root, env):
        prepare(root, env, case)

    frames, indexes = [], []
    with first_launch(
        exe, reference, options=options, content=SOURCE, name="sample.rs", prepare=setup, enable_plugins=() if case == "disabled" else ("git",)
    ) as (ed, cfg):
        root = cfg.parents[1]
        files = working_files(root)
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for i, step in enumerate(["", *CASES[case]]):
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step:
                ed.send(step, frame=False)
            opening = step in (OPEN, ":GitDashboard\r") and case != "disabled"
            if opening:
                ed.wait(lambda: ed.lines.get(1, "").strip() == "Git")
                if case == "clean":
                    ed.sees("Working tree clean")
                elif case == "outside":
                    ed.sees("Git status failed")
                elif case == "empty":
                    ed.sees("Untracked")
                elif ed.cols >= 96:
                    ed.sees("Hunk 1 of 1")
            if case == "open-file" and i == 3:
                # Git paints the removal sign after the empty buffer opens.
                # Both the target buffer and the later sign have to appear.
                ed.wait(lambda: "zapped.txt" in ed.lines[ed.rows - 1])
                ed.wait(lambda: ed.lines.get(1, "").startswith("‾"))
            if step in ("s", "S", "u", "U"):
                # Staging triggers an immediate refresh and the next one-second
                # directory poll. Compare the settled view after both.
                settle(ed, 1.1)
                ed.wait(lambda: "Loading " not in ed.lines.get(ed.rows - 1, ""))
                settle(ed, 0.15)
            else:
                settle(ed, 0.42 if not step or opening or str(step).startswith(":") else 0.24)
            assert working_files(root) == files, (case, step)
            if case != "outside":
                index = check_index(case, step, root, ed.env)
                if case not in STAGING and indexes:
                    assert index == indexes[0], (case, step, index)
                indexes.append(index)
            if case == "open-file" and i >= 3:
                assert "zapped.txt" in ed.lines[ed.rows - 1] and not (root / "zapped.txt").exists()
            frames.append((*grid(ed), styled_cells(ed)))
    return frames, indexes


def compare(red, cases):
    total = passed = checks = 0
    for name in cases:
        before, expected = run(red, True, name)
        after, actual = run(BINARY, False, name)
        assert expected == actual, (name, expected, actual)
        checks += len(actual)
        for i, (old, new) in enumerate(zip(before, after, strict=True)):
            total += 1
            diff = difference(old, new)
            if diff:
                print(f"{name} {i} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} styled Git frames, {checks} index comparisons and {total} working file checks.")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
