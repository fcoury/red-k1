"""Check before/after columns and preview ownership in isolated Git repositories."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, first_launch, git, settle, prepare, working_files, SOURCE, BASE
from terminal_views import difference, grid, styled_cells

DIFF, NEXT, BACK = ":GitDiff HEAD\r", "\t", ":q\r"
IN = [DIFF, NEXT]
VIEW = [*IN, "j", "j"]


def pointer(x, y, button=0):
    press = f"\x1b[<{button};{x};{y}M"
    return press + (f"\x1b[<{button};{x};{y}m" if button == 0 else "")


WORDS = {
    "word-count": ("let count = 1;", "let count = 4;"),
    "word-unicode": ('    let café = "旧";', '  let café = "新";'),
    "word-insert": ("let count = 1;\nreturn count;", "\nlet count = 4;\nreturn count;"),
    "word-realign": ("let count = 1;\nreturn count;", "log_start();\nlet count = 4;\nreturn count + 1;"),
    "word-phrase": ("    call(old first, keep);", "  call(new second, keep);"),
    "word-unrelated": ("destroy_world(old);", "render_frame(next);"),
    "word-whitespace": ("    do_work();", "\tdo_work();  "),
    "word-guard": ("if (valid(item)) {\n    return item;\n}", "if (!valid(item)) continue;\nreturn item;"),
    "word-comment": ("// it’s ready for preview now", "// it’s ready for review now"),
    "word-emoji": ('let mood = "☀️";', 'let mood = "👩‍💻";'),
    "word-number": ("let cost = 123.45;", "let cost = 1,245.67;"),
    "word-wrap": ("let numbers = [" + "key, " * 13 + "old];", "let numbers = [" + "key, " * 13 + "new];"),
    "word-tabs": ("\tlet value = first;\n\tlet tail = 1;", "\tlet value = other;\n\tlet tail = 2;"),
    "word-tab-wrap": ("\t" + "name " * 17 + "old();", "\t" + "name " * 17 + "new();"),
    "word-mixed": ('call("one", "two", "old", "three");', 'call("one", "two", "new", "three");'),
    "word-spaces": ("let  a = tea, rest;", "let a = coffee, rest;"),
    "word-link": ('show("🌊🌊 章", 1234, ok);', 'show("🌊🌊 字", 1276, ok);'),
    "word-repeat": ("let x = first + x;", "let x = second + x;"),
    "word-cjk": ('let msg = "你好世界";', 'let msg = "你好朋友";'),
    "word-light": ("let sum = x + 1;", "let sum = x + 2;"),
}
MANY = "".join(f"let item_{i} = {i};\n" for i in range(1, 100))
CASES = {
    "start": [DIFF, "q", "q"],
    "focus": [*IN, "j", "j", "h", "l", "k", "k", NEXT],
    "toggle": [*VIEW, "v", "j", "v", "h", "v", "v"],
    "source": [*VIEW, "p", BACK],
    "target": [*VIEW, "p", "x", ":w\r", BACK],
    "left": [*VIEW, "h", "p", BACK],
    "target-left": [*VIEW, "h", "p", "j", BACK],
    "target-reopen": [*VIEW, "p", BACK, "h", "p", BACK, "l", "p", BACK],
    "unified": [*IN, "v", "j", "j", "p", BACK, "j", "p", BACK],
    "metadata": [*IN, "M", "gg", "G", "M", "gg", "j"],
    "scopes": [*VIEW, "W", "H", "M", "v", "W", "H", "M"],
    "narrow": [(65, 21), *IN, "j", "h", "l", "v", "v"],
    "stack": [(80, 36), *VIEW, "W", "v", "v"],
    "resize": [*VIEW, (60, 18), "l", "j", (142, 35), "v"],
    "hidden": [*VIEW, "\x17o", "h", "l", "\x17o", "\x17w"],
    "light": [*IN, "j", "j", "h", "j", "k", "l", "v"],
    "working": [":GitDiff working\r", NEXT, "j", "j", "p", BACK],
    "staged": [":GitDiff staged\r", NEXT, "j", "j", "p", BACK],
    "cached": [":GitDiff cached\r", NEXT, "v", "j", "j", "j", "p", BACK],
    "one-path": [":GitDiff HEAD -- sample.rs\r", NEXT, "j", "j", "p", BACK],
    "two-revs": [":GitDiff HEAD^ HEAD\r", NEXT, "j", "j", "h", "p", BACK],
    "dot-dot": [":GitDiff HEAD^..HEAD\r", NEXT, "j", "j", "p", BACK],
    "unequal": [*IN, "j", "j", "j", "h", "k", "h", "j", "G", "gg"],
    "no-final-newline": [*IN, "G", "h", "k", "l", "gg", "v"],
    "long": [*IN, "j", "j", "W", "$", "h", "0", "v", "W"],
    "read-only": [*IN, "s", "S", "u", "U", "j", "j"],
    "escape": [DIFF, "\x1b", "\x1b"],
    "both": [*IN, "p", BACK, "l", "p", BACK],
    "hints": [*IN, "?", "\x1b", "v", "?", "\x1b"],
    "click-before": [DIFF, pointer(67, 7), "p", BACK],
    "click-after": [DIFF, pointer(112, 7), "p", BACK],
    "click-context": [DIFF, pointer(112, 6), "j", "p", BACK],
    "click-wheel": [DIFF, pointer(112, 7), pointer(112, 7, 65), pointer(112, 7, 64)],
    "click-wrap": [DIFF, pointer(115, 9), "W", "$", "0", "v"],
    "shorter": [(35, 22), *IN, "h", "j", "v", "v", (90, 31)],
    "fallback": [(32, 22), *IN, "l", "j", "k", "v", "v", (100, 24)],
    "lopsided": [*IN, "W", "l", "$", "\x1b[D", "h", "$", "0", "v"],
    "hunks": [*IN, "]h", "]h", "[h", "G", "gg", "M", "M"],
    "page": [*IN, "\x06", "\x02", "\x04", "\x15", "G", "gg"],
    "all-lines": [*IN, "j", "G", "k", "gg", "j", "M", "gg", "G", "M"],
    "add-only": [*IN, "h", "p", BACK, "j", "l", "j"],
    "remove-only": [*IN, "l", "p", BACK, "j", "h", "j"],
    "no-revisions": [":GitDiff\r"],
    "reject-options": [":GitDiff --cached\r"],
    "dangling-path": [":GitDiff HEAD --\r"],
    "reject-extra": [":GitDiff HEAD HEAD other\r"],
    "missing-revision": [":GitDiff HEAD absent\r"],
    **{name: [*IN, "H", "j", "l", "v", "gg", "W", "$", "H"] for name in WORDS},
}
REJECTED = {"no-revisions", "reject-options", "dangling-path", "reject-extra", "missing-revision"}


def worktree(case):
    if case in WORDS:
        return WORDS[case][1] + "\n"
    if case == "unequal":
        return SOURCE.replace("fresh();", "fresh();\n    extra();\n    π();")
    if case == "no-final-newline":
        return SOURCE.rstrip("\n")
    if case == "hunks":
        return MANY.replace(" = 2;", " = 91;").replace(" = 40;", " = 89;").replace(" = 89;", " = 12;")
    if case in ("page", "all-lines"):
        return MANY.replace(" = ", " = 8 + ")
    if case == "add-only":
        return BASE.replace("    old();", "    old();\n    new1();\n    new2();")
    if case == "remove-only":
        return BASE.replace("    old();\n", "")
    if case in ("long", "lopsided", "click-wrap"):
        return SOURCE.replace("fresh();", "fresh(" + ", ".join(f"argument_{i}" for i in range(18)) + ");")
    return SOURCE


def run(exe, reference, home, case):
    source = worktree(case)
    options = ["key_hints.enabled=false"]
    if case == "light" or case.endswith("-light"):
        options.append("theme=red-light.json")
    if case.startswith("target"):
        options.append("markdown_link_split_focus=target")

    def setup(root, env):
        prepare(root, env, "one")
        if case in {"page", "all-lines", "hunks"} or case in WORDS:
            initial = WORDS[case][0] + "\n" if case in WORDS else MANY
            (root / "sample.rs").write_text(initial)
            git(root, env, "add", "sample.rs")
            when = dict(env, GIT_AUTHOR_DATE="2020-02-02T10:00:00+0000", GIT_COMMITTER_DATE="2020-02-02T10:00:00+0000")
            git(root, when, "commit", "-qm", "Numbered lines")
        (root / "sample.rs").write_text(source)
        if case in {"staged", "cached", "two-revs", "dot-dot"}:
            git(root, env, "add", "sample.rs")
        if case in {"two-revs", "dot-dot"}:
            when = dict(env, GIT_AUTHOR_DATE="2020-02-02T10:00:00+0000", GIT_COMMITTER_DATE="2020-02-02T10:00:00+0000")
            git(root, when, "commit", "-qm", "Second revision")

    views = []
    with first_launch(exe, reference, options=options, name="sample.rs", content=source, home=home,
                      prepare=setup, enable_plugins=("git",), expect_welcome=False) as (ed, cfg):
        ed.resize(126, 27)
        ed.sees("WELCOME TO RED")
        ed.send("q", frame=False)
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        files = working_files(home)
        index = git(home, ed.env, "ls-files", "--stage", "-z")
        head = git(home, ed.env, "rev-parse", "HEAD")
        for step in CASES[case]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
                if step.startswith(":GitDiff") and case not in REJECTED:
                    ed.wait(lambda: "Range" in ed.screen and "Loading" not in ed.screen, timeout=8)
                if step in ("q", "\x1b") and case in ("start", "escape") and len(views) == 1:
                    # The ordinary dashboard returns before its async stats.
                    ed.wait(lambda: "Range" not in ed.screen and "+1 −1" in ed.lines.get(5, ""))
                if step == "p":
                    ed.sees("read-only preview")
                    if case in {"both", "click-before", "click-after", "click-context"}:
                        before = case == "click-before" or (case == "both" and len(views) == 2)
                        expected = "old();" if before else "fresh();"
                        assert expected in ed.lines[1].split("│")[-1], (case, ed.screen)
                if step == BACK:
                    ed.sees("Range")
            settle(ed, 0.45 if str(step).startswith(":GitDiff") or step in ("q", "p") else 0.18)
            views.append((*grid(ed), styled_cells(ed)))
            assert git(home, ed.env, "ls-files", "--stage", "-z") == index
            assert working_files(home) == files
        assert git(home, ed.env, "rev-parse", "HEAD") == head
    return views


def compare(red, names):
    frames = failures = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-range-") as tmp:
            home = Path(tmp).resolve() / "repo"
            original = run(red, True, home, name)
            home.rename(home.with_name("reference"))
            port = run(BINARY, False, home, name)
            for i, (a, b) in enumerate(zip(original, port, strict=True)):
                frames += 1
                if reason := difference(a, b):
                    print(name, "frame", i, repr(CASES[name][i]), reason)
                    failures += 1
    print(f"{frames-failures}/{frames} Git range grids, {frames} index checks, {len(names)} HEAD checks.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
