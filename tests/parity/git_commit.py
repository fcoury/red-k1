"""Drive the manual Git commit editor in private, local-only repositories."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, ESC, OPEN, SOURCE, first_launch, git, prepare, settle, working_files
from terminal_views import difference, grid, styled_cells

ENTER, DOWN = "\r", "\x0e"
MENU = [OPEN, "c"]
WRITE, AMEND, KEEP, CANCEL = [DOWN * n + ENTER for n in range(1, 5)]
DRAFT = [*MENU, WRITE]
SUBJECT = "Update café and 🌊"
TYPE = "i" + SUBJECT
SAVE, QUIT, CONFIRM = ":w\r", ":q\r", "\x1b[D" + ENTER
CASES = {
    "menu": [*MENU, DOWN, DOWN, DOWN, DOWN, ESC, "q"],
    "filter": [*MENU, "write", ENTER, QUIT],
    "decline": [*MENU, CANCEL, "q"],
    "cancel": [*DRAFT, TYPE, ESC, QUIT],
    "empty": [*DRAFT, SAVE],
    "write": [*DRAFT, TYPE, ESC, SAVE],
    "write-quit": [*DRAFT, TYPE, ESC, ":wq!\r"],
    "multiline": [*DRAFT, "i\x1b[200~" + SUBJECT + "\n\nDetails — ready.\x1b[201~", ESC, SAVE],
    "undo": [*DRAFT, TYPE, ESC, "u", "\x12", SAVE],
    "dirty": ["A unsaved", ESC, *DRAFT, TYPE, ESC, SAVE, "u"],
    "split": [OPEN, "q", ":vs notes.md\r", "j", *DRAFT, TYPE, ESC, SAVE, "\x17w"],
    "unstaged": [*DRAFT, TYPE, ESC, SAVE],
    "light": [*DRAFT, TYPE, ESC, QUIT],
    "top": [*MENU, DOWN, ESC],
    "narrow": [(70, 21), *DRAFT, TYPE, ESC, QUIT],
    "amend-cancel": [*MENU, AMEND, "cc" + SUBJECT, ESC, SAVE, ENTER],
    "amend": [*MENU, AMEND, "cc" + SUBJECT, ESC, SAVE, CONFIRM],
    "amend-keep-cancel": [*MENU, KEEP, ENTER, "q"],
    "amend-keep": [*MENU, KEEP, CONFIRM],
}
CREATE = {"write", "write-quit", "multiline", "undo", "dirty", "split", "unstaged"}
REWRITE = {"amend", "amend-keep"}


def run(exe, reference, root, name):
    options = ["key_hints.enabled=false", "completion.auto_trigger=false"]
    if name == "light":
        options.append("theme=red-light.json")
    if name == "top":
        options.append("picker.input_position=top")

    source = SOURCE
    if name == "unstaged":
        source = SOURCE + "// leave uncommitted\n"

    def setup(folder, env):
        env.update(GIT_AUTHOR_DATE="2020-02-04T11:00:00+0000", GIT_COMMITTER_DATE="2020-02-04T11:00:00+0000")
        prepare(folder, env, "one")
        git(folder, env, "config", "user.name", "Test")
        git(folder, env, "config", "user.email", "local@example.invalid")
        git(folder, env, "add", "sample.rs")
        (folder / "sample.rs").write_text(source)
        assert not git(folder, env, "remote")

    frames = []
    with first_launch(exe, reference, options=options, content=source, name="sample.rs", home=root,
                      prepare=setup, enable_plugins=("git",)) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        ed.resize(126, 27)
        settle(ed, 0.24)
        files = working_files(root)
        before = git(root, ed.env, "rev-parse", "HEAD").strip()
        index = git(root, ed.env, "ls-files", "--stage", "-z")
        sent = False
        for i, step in enumerate(CASES[name]):
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
                if step == "q" and name == "split":
                    ed.wait(lambda: ed.lines.get(2, "").startswith("┃"))
                if step == OPEN:
                    ed.sees("Staged")
                    ed.sees("Hunk 1 of 1")
                if step == "c":
                    ed.sees("Write message")
                if (step in (WRITE, AMEND) and not sent) or (name == "filter" and step == ENTER):
                    ed.sees("[Git Commit].gitcommit")
                if step == KEEP or (step == SAVE and name.startswith("amend")):
                    ed.sees("[ Amend commit ]  [ Cancel ]")
                    ed.sees("Rewrite HEAD")
                    assert git(root, ed.env, "rev-parse", "HEAD").strip() == before
                    sent = True
                if (step.startswith(":w") and name in CREATE) or (sent and step == CONFIRM):
                    ed.wait(lambda: git(root, ed.env, "rev-parse", "HEAD").strip() != before, timeout=6)
                if step in (SAVE, QUIT, ":wq!\r"):
                    ed.wait(lambda: "[Git Commit].gitcommit" not in ed.screen)
            settle(ed, 0.55 if step in (OPEN, "c", SAVE, QUIT, ":wq!\r", CONFIRM) else 0.2)
            if step == OPEN:
                ed.wait(lambda: "Loading " not in ed.lines.get(ed.rows - 1, ""))
            frames.append((*grid(ed), styled_cells(ed)))
            assert working_files(root) == files, (name, i)
            assert git(root, ed.env, "ls-files", "--stage", "-z") == index, (name, i)
            assert not (root / "[Git Commit].gitcommit").exists()

        # write-tree may refresh the index, triggering a second dashboard fetch.
        # Check the unchanged index at the end, after sampling all the frames.
        tree = git(root, ed.env, "write-tree").strip()
        current = git(root, ed.env, "rev-parse", "HEAD").strip()
        log = git(root, ed.env, "log", "-1", "--format=%B")
        parent = git(root, ed.env, "show", "-s", "--format=%P", "HEAD").strip()
        if name in CREATE | REWRITE:
            expected = "Initial import" if name == "amend-keep" else SUBJECT
            if name == "multiline":
                expected += "\n\nDetails — ready."
            assert log == (expected + "\n\n").encode(), (name, log)
            assert current != before
            assert parent == (b"" if name in REWRITE else before), (name, parent, before)
            assert git(root, ed.env, "rev-parse", "HEAD^{tree}").strip() == tree
            assert git(root, ed.env, "show", "HEAD:sample.rs") == SOURCE.encode()
        else:
            assert current == before, (name, current, before)
        return frames, (log, parent, tree, index)


def compare(red, cases):
    total = failures = commits = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-commit-") as tmp:
            home = Path(tmp).resolve() / "repo"
            original, expected = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            port, actual = run(BINARY, False, home, name)
            assert expected == actual, (name, expected, actual)
            commits += name in CREATE | REWRITE
            for i, (a, b) in enumerate(zip(original, port, strict=True)):
                total += 1
                if reason := difference(a, b):
                    print(name, "frame", i, repr(CASES[name][i]), reason)
                    failures += 1
    print(f"{total-failures}/{total} Git commit frames, {total} index and file checks, {commits} commit objects.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
