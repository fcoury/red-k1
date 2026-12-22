"""Find Files on isolated workspaces, with the editor state outside discovery."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

OPEN, HX, ESC, ENTER = "\x10", " f", "\x1b", "\r"
DOWN, UP, F1, F4, F6 = "\x0e", "\x10", ESC + "OP", ESC + "OS", ESC + "[17~"
TOGGLE, REFRESH = "\x05", "\x12"
BASE = [OPEN, DOWN, "main", DOWN, UP, ":3", ENTER]
PATHS = ["alpha.txt", "docs/notes.txt", "src/sample.rs", "src/old.rs", "src/foo/main.rs",
         "sub/main.rs", "with spaces/abc.txt", ".hidden", "omitted/name.txt"]
TEXT = 'fn main() {\n    let two = 3;\n    println!("three");\n}\n'
CASES = {
    "default": (96, 26, BASE),
    "wide": (137, 34, BASE),
    "close": (86, 22, [OPEN, ESC]),
    "narrow": (44, 18, BASE),
    "short": (92, 10, BASE),
    "resize": (104, 26, [OPEN, "main", DOWN, (85, 21), (135, 33), ENTER]),
    "top": (96, 25, BASE),
    "light": (112, 28, BASE),
    "helix": (124, 36, [HX, "main", ":3", ENTER, "\x0f"]),
    "helix-v": (147, 33, [HX, "main:2", "\x16", "\x0f"]),
    "helix-h": (123, 35, [HX, "main:3", "\x13"]),
    "vim-v": (132, 31, [OPEN, "main:2", "\x16", ESC]),
    "vim-h": (110, 28, [OPEN, "main", "\x13", ESC]),
    "burst": (114, 27, [OPEN+"sample", ENTER]),
    "command": (93, 26, [OPEN, ">", "wrap", ESC]),
    "greater": (114, 24, [OPEN, "src", ">", "\x7f", ESC]),
    "hidden": (146, 33, [OPEN, ".hid", TOGGLE, F6, ESC]),
    "ignored": (92, 24, [OPEN, "omitted", TOGGLE, F6, ESC]),
    "persist": (99, 29, [OPEN, TOGGLE, ESC, OPEN, "hidden", F6, ESC]),
    "reset": (98, 26, [OPEN, TOGGLE, F6, ESC]),
    "refresh": (131, 32, [OPEN, "newname", "create", REFRESH, ENTER]),
    "history": (103, 28, [OPEN, "main:3", ENTER, OPEN, "other", ESC+"[104;5u", "\x0c", ESC]),
    "legacy-bs": (103, 28, [OPEN, "main:3", ENTER, OPEN, "other", "\x08", "\x0c", ESC]),
    "no-matches": (84, 21, [OPEN, "none-at-all", ENTER, ESC]),
    "preview": (115, 35, [OPEN, ESC+"p", DOWN, F4, ESC]),
    "cursor": (92, 19, [OPEN, UP, DOWN, "\x1b[6~", "\x1b[5~", ESC]),
    "help": (106, 29, [OPEN, F1, ESC, ESC]),
    "helix-help": (126, 35, [HX, F1, ESC, ESC]),
    "prefix": (102, 29, [OPEN, "s", "a", "m", "\x7f", "\x7f", "\x7f", ESC]),
    "basename": (130, 28, [OPEN, "rs", "main", "\x7f", ESC]),
    "parent": (82, 18, [OPEN, "sr", "c/m", ESC]),
    "directory": (118, 23, [OPEN, "foo", ESC]),
    "utf8": (107, 24, [OPEN, "海", "🌺", ENTER]),
    "mixed-case": (91, 20, [OPEN, "Ma", "\x7f", "A", ESC]),
    "line-start": (120, 31, [OPEN, "alpha:0", ENTER]),
    "line-end": (132, 27, [OPEN, "alpha:900", ENTER]),
    "incomplete": (105, 34, [OPEN, "src/sam:", ENTER]),
    "suffix": (99, 28, [OPEN, "sample:2", "\x7f", "4", ENTER]),
    "colon": (115, 31, [OPEN, ":2", ESC]),
    "filename-colon": (119, 27, [OPEN, "a:b", ":3", ENTER]),
    "links": (110, 29, [OPEN, "alias", ENTER]),
    "blank": (90, 24, [OPEN, "  ", ESC]),
    "many": (119, 28, [OPEN, "piece", "\x04", "\x04", "\x15", "036", ENTER]),
    # With a footer, each page at 119×28 moves 16 results. Keep
    # the old 31-page sequence and also cross the 500-entry boundary.
    "many-pages": (119, 28, [OPEN, "piece", *(["\x04"] * 31), ENTER]),
    "past-500": (119, 28, [OPEN, "piece", *(["\x04"] * 32), ENTER]),
    "last-result": (120, 31, [OPEN, "piece", *(["\x04"] * 30), DOWN, ENTER]),
    "preserve": (112, 24, [OPEN, "main", DOWN, ":2", ENTER]),
    "overflow": (110, 24, [OPEN, "alpha:999999999999999999999999999999", ENTER]),
    "zero": (103, 28, [OPEN, "sample:00", ENTER]),
    "move-after-query": (121, 31, [OPEN, "src", DOWN, "f", UP, ESC]),
    "cache": (91, 20, [OPEN, ESC, "create", OPEN, "newname", REFRESH, ENTER]),
    "write": (123, 27, [OPEN, ESC, ":e newname\r", "ix", ESC, ":w\r", OPEN, "newname", ESC]),
    "save-as": (132, 28, [OPEN, ESC, ":w newname\r", OPEN, "newname", ESC]),
    "ignore-save": (112, 30, [OPEN, ESC, ":e .ignore\r", "G", "oalpha.txt", ESC, ":w\r", OPEN, "alpha", ESC]),
    "ctrl-c": (115, 25, [OPEN, "sample", "\x03"]),
    "alt-bs": (110, 27, [OPEN, "main.rs extra", ESC+"\x7f", ENTER]),
    "paste": (124, 24, [OPEN, ESC+"[200~sample:3"+ESC+"[201~", ENTER]),
    "cutoff-parent": (78, 19, [OPEN, "short", DOWN, ESC]),
    "refine-and-open": (115, 25, [OPEN, "src", "main", ENTER]),
    "all-help": (115, 32, [OPEN, F1, "\t", ESC, ESC]),
    "hidden-only": (115, 29, [OPEN, TOGGLE, F6, ESC]),
    "ignored-only": (115, 29, [OPEN, TOGGLE, F6, ESC]),
    "ctrl-r-cancel": (107, 25, [OPEN+"sam", REFRESH+ESC, OPEN, "alpha", ENTER]),
    "long": (93, 24, [OPEN, "long", "\x06", "\x02", ESC]),
    "git": (111, 31, [OPEN, "omit", TOGGLE, F6, ESC]),
    "git-worktree": (123, 26, [OPEN, "omit", TOGGLE, F6, ESC]),
}


def setup(home, env, name):
    root = home / "repo"
    for editor in ("red", "red-k1"):
        folder = home / "config" / editor
        folder.mkdir(parents=True)
        (folder / "config.toml").touch()
    ignore = ".ignore"
    if name.startswith("git"):
        ignore = ".gitignore"
        if name == "git-worktree":
            env.update(GIT_AUTHOR_DATE="2025-01-01T00:00:00Z", GIT_COMMITTER_DATE="2025-01-01T00:00:00Z")
            git(home, env, "init", "-q", "-b", "main", "base")
            git(home / "base", env, "commit", "--allow-empty", "-qm", "init")
            # first_launch already created the source. Park it until
            # Git has populated the linked checkout.
            root.rename(home / "initial")
            git(home / "base", env, "worktree", "add", "-q", "--detach", str(root))
            (home / "initial/orig.txt").rename(root / "orig.txt")
        else:
            git(root, env, "init", "-q", "-b", "main")
    (root / ignore).write_text("omitted/\n")
    for path in PATHS:
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(TEXT if path.endswith(".rs") else f"{path}\nsecond\nthird\n")
    (root / ".bare").mkdir()
    (root / ".bare/omitted").touch()
    if name == "links":
        (root / "alias").symlink_to("alpha.txt")
        (root / "alias-dir").symlink_to("src", target_is_directory=True)
        (root / "alias-broken").symlink_to("missing")
    if name == "utf8":
        (root / "海").mkdir()
        (root / "海/花🌺.txt").write_text("flowers\n")
    if name == "filename-colon":
        (root / "a:b").write_text("line 1\nline 2\nline 3\n")
    if name == "mixed-case":
        (root / "MAJOR").touch()
        (root / "Main.rs").touch()
    if name in ("hidden-only", "ignored-only"):
        for editor in ("red", "red-k1"):
            folder = home / "config" / editor / "picker-filters"
            folder.mkdir(exist_ok=True)
            slot = folder / (hashlib.sha256(bytes(root)).hexdigest() + "-files.json")
            slot.write_text(json.dumps({name.split("-")[0]: True}))
    if name == "cutoff-parent":
        folder = root / ("really-long-" * 8)
        folder.mkdir()
        (folder / "short.md").write_text("title\n")
        (root / "short.txt").write_text("text\n")
    if name in ("many", "many-pages", "past-500", "last-result"):
        for i in range(560):
            (root / f"piece{i:03}.txt").write_text(f"row {i}\n")
    if name == "long":
        (root / "long.txt").write_text("".join(f"long line {i}\n" for i in range(150)))


def run(exe, reference, name, home):
    width, height, steps = CASES[name]
    options = ["key_hints.enabled=false"]
    if name.startswith("helix"):
        options.append("editing_model=helix")
    if name == "top":
        options.append("picker.input_position=top")
    if name == "light":
        options.append("theme=red-light.json")
    frames = []
    with first_launch(
        exe, reference, home=home, workspace="repo", name="repo/orig.txt",
        options=options, prepare=lambda root, env: setup(root, env, name), expect_welcome=False,
    ) as (ed, cfg):
        root = home / "repo"
        ed.sees("untouched")
        ed.resize(width, height)
        settle(ed, 0.23)
        for step in steps:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step == "create":
                (root / "newname").write_text("fresh\n")
            else:
                ed.send(step, frame=False)
            if name == "refine-and-open" and step == "main":
                ed.sees("1/8")
                ed.sees("/ srcmain")
            settle(ed, 0.27 if step in (OPEN, HX, REFRESH, TOGGLE, F6) else 0.15)
            ed.wait(lambda: all(s not in ed.screen for s in ("Scanning…", "Searching…", "Refreshing…", "Loading files…")))
            frames.append((*grid(ed), styled_cells(ed)))
        if name in ("many-pages", "past-500", "last-result"):
            index = {"many-pages": 496, "past-500": 512, "last-result": 559}[name]
            assert f"piece{index}.txt" in ed.screen and f"row {index}" in ed.screen, ed.screen
            assert "Find Files" not in ed.screen, ed.screen
        if name == "write":
            assert (root / "newname").read_text() == "x\n"
        if name == "ignore-save":
            assert "alpha.txt" in (root / ".ignore").read_text()
        slot = cfg / "picker-filters" / (hashlib.sha256(bytes(root)).hexdigest() + "-files.json")
        visibility = json.loads(slot.read_text()) if slot.exists() else None
        history = cfg / "preferences.json"
        records = json.loads(history.read_text()).get("picker_history", {}) if history.exists() else {}
        return frames, visibility, records.get("find_files", [])


def compare(red, cases):
    failed = total = states = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-files-") as tmp:
            home = Path(tmp).resolve() / "project"
            before, filters, history = run(red, True, name, home)
            home.rename(home.with_name("reference"))
            after, actual, saved = run(BINARY, False, name, home)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(name, i, repr(CASES[name][-1][i]), diff)
                    failed += 1
            if (filters, history) != (actual, saved):
                print(name, "preferences", (filters, history), (actual, saved))
                states += 1
    print(f"{total-failed}/{total} styled Find Files screens, {len(cases)-states}/{len(cases)} preference checks matched.")
    if failed or states:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
