"""Compare the bundled NeoTree command, its panel and all editor cells through two session owners."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

SOURCE = "fn main() {\n    let a = 0;\n}\n"
OPEN = "\x05"
ESC = "\x1b"

CASES = {
    "root": [OPEN, "k", "k", "j", "j", ESC, OPEN, "q"],
    "direct": [":NeoTree\r", "l", "j", "h", "q"],
    "nickname": [":neotree\r", "l", "j", "h", "q"],
    "explorer": [":explorer\r", "l", "j", "h", "q"],
    "dir": [":NeoTreeDocumentDirectory\r", "j", ESC, "q"],
    "workspace": [":NeoTreeFileWorkspace\r", "j", ESC, "q"],
    "plain": [OPEN, "k", "k", "j", "l", "h", ESC],
    "helix": [OPEN, "k", ESC, OPEN, "q"],
    "disabled": [OPEN, ":NeoTree\r", ESC],
    "insert": ["i", OPEN, "k", ESC, "q"],
    "top": [OPEN, "g", "g", "j", "j", "k", "G", "h", "l"],
    "tabs": [OPEN, "\t", "k", "\t", "j", "\t", ESC],
    "toggle": [OPEN, OPEN, OPEN, ESC, "j", OPEN],
    "focus": [OPEN, "\x17l", "j", "\x17h", "q"],
    "refresh": [OPEN, "R", "j", "\r", ESC],
    "narrow": [(54, 16), OPEN, "g", "G", "k", "k", ESC],
    "light": [OPEN, "k", "k", "k", ESC],
    "activate": [OPEN, "k", "\r", "j", "\x0f", "\t"],
    "into": [OPEN, "k", "k", "\r", "j", "\r", "\x0f"],
    "root-close": [OPEN, "gg", " ", " ", "\r", "\r", "q"],
    "left-file": [OPEN, "h", "h", "l", "l", "j", "k", "q"],
    "folder": [OPEN, "kkk", "h", "l", "\x1b[C", "\x1b[D", "q"],
    "copymark": [OPEN, "y", "k", "x", "\x12", "q"],
    "select": [OPEN, "\t", "k", "\t", "y", "\x12", "q"],
    "repeat": [OPEN, "3k", "4j", "1G", "gg", "2j", ESC],
    "wheel": [OPEN, "\x1b[<65;10;3M", "\x1b[<64;9;8M", "q"],
    "click": [OPEN, "\x1b[<0;9;2M", "\x1b[<0;9;2m", "\x1b[<0;9;3M", "\x1b[<0;9;3m", ESC],
    "clickfile": [OPEN, "\x1b[<0;10;7M", "\x1b[<0;10;7m", ESC, "\x0f"],
    "double": [OPEN, "\x1b[<0;10;7M\x1b[<0;10;7m" * 2, ESC],
    "split": [OPEN, "k", "v", "\x17l", "q"],
    "tabs2": [OPEN, "\t", "\t", ESC, OPEN, OPEN, ESC],
    "bottom": [OPEN, "G", "k", "\x1b[H", "\x1b[F", "q"],
    "close": [OPEN, "\x17c", OPEN, ESC],
    "toggleinsert": ["iinserted", OPEN, OPEN, "u"],
    "vertical": [OPEN, "\x17>", "\x17L", "\x17H", "\x17J", "\x17K", ESC],
    "zoom": [OPEN, "\x17z", "\x17z", "\x17w", "\x17w", "q"],
    "many": [OPEN, "G", "\x15", "\x04", "\x1b[5~", "\x1b[6~", (65, 14), "gg", ESC],
    "hundreds": [OPEN, "G", "k", "\x1b[5~", "gg", "q"],
    "colors": [OPEN, "G", "k", "j", ESC],
    "glyphs": [(152, 43), OPEN, "G", "q"],
    "nested": [OPEN, "k", "k", "l", "j", "l", "j", "k", ESC],
    "hidden": [OPEN, ESC, "j", OPEN, OPEN, ESC],
    "workspace2": [":NeoTreeFileWorkspace\r", "\x17l", ":NeoTreeFileWorkspace\r"],
    "refresh2": [OPEN, "R", "\x17w", "j", "\x17w", "q"],
    # Help can close by selection or cancellation. The same tree must
    # still own the next key, including a request to open help again.
    "help": [OPEN, "?", "j", ESC, "q"],
    "help-repeat": [OPEN, "?", "/", "k", "\r", "?", ESC, "j", "?", ESC, "q"],
    "badhelp": [OPEN, "?", OPEN, ESC, ":NeoTree\r", ESC, "j"],
    "early-again": [OPEN + OPEN, OPEN, "q"],
    "early-jump": [OPEN + "\x17>", "\x17J", "\x17l", OPEN],
    "endcount": [OPEN, "33k", "j", "q", ESC],
    "counts": [OPEN, "G", "k", "\x02", "\x06", "\x04", "\x15", ESC],
    "pagewheel": [OPEN, "G", "\x1b[<64;8;11M", "\x1b[<64;8;11M", "\x1b[<65;8;11M", "q"],
    "type-valid": ["A // more", OPEN, OPEN, "u"],
    "type-invalid": ["iabc", OPEN, OPEN, "u"],
    "inactive": [OPEN, ESC, "\x1b[<0;9;7M\x1b[<0;9;7m", "j", "\r"],
    "blank": [OPEN, "\x1b[<0;9;22M\x1b[<0;9;22m", ESC],
    "jump": ["j", OPEN, "k", "\r", "\x0f", "\t"],
    "cwd": [OPEN, "\x17l", ":NeoTreeDocumentDirectory\r", "\x17l", ":NeoTree\r"],
    "remap": [OPEN, ESC],
    "shortcut": [" .", " .", " .", "q"],
    "watch": [OPEN, "ADD", "RENAME", "HIDE", "q"],
    "wide": [(141, 41), OPEN, "k", "\t", "y", ESC],
    "nord": [OPEN, "k", "k", "k", "G", ESC],
    "directions": [OPEN, "\x17h", "\x17j", "\x17k", "\x17l", "\x17h", ESC],
    "left-top": [OPEN, "\x17K", "\x17h", "\x17k", "\x17l", "\x17j", ESC],
    "right-side": [OPEN, "\x17L", "\x17j", "\x17l", "\x17k", "\x17h", ESC],
    "scroll-tall": [OPEN, "G", "\x02", "\x02", "\x06", "\x06", "\x15", "\x04", "q"],
    "move-top": [OPEN, "G", "\x1b[5~", "\x1b[<64;9;4M", "\x1b[<65;9;4M", "g", ESC],
    "ctrl-close": [OPEN, "\x17q", OPEN, ESC],
    "hide-only": [OPEN, "\x17o", OPEN, ESC],
    "type-fresh": [OPEN, "k", ESC],
    "type-form": ["i// ", OPEN, OPEN, "u"],
    "inactive-help": [OPEN, "?", ":NeoTree\r", "j", "k"],
    "click-dir": [OPEN, "\x1b[<0;10;2M\x1b[<0;10;2m" * 2, "j", ESC],
    "close-and-reopen": [OPEN, "k", "q", OPEN, "j", "q"],
    "dir-activate": [":NeoTreeDocumentDirectory\r", "k", "\r", "\x0f"],
    "long": [(69, 16), OPEN, "g", "\x1b[B", "j", "j", "G", ESC],
}

SEARCH = {
    "search": [OPEN, "/", "ma", "in", "\x0e", "\x10", ESC, "q"],
    "dirfind": [OPEN, "D", "s", "r", "\r", "j", "q"],
    "filter": [OPEN, "f", "a", "\r", "j", "k", "f", "\x7f", "do", ESC, "q"],
    "no-match": [OPEN, "/", "zzzzz", "\r", "\x7f", "\x15", ESC, "q"],
    "search-jump": [OPEN, "/", "read", "\r", "\x0f"],
    "burst": [OPEN, "/main", "r", ESC, "q"],
    "burst-command": [OPEN, "fmain", "\r:set nonumber\r", "j", "q"],
    "motion-command": [OPEN, "k:set nonumber\r", "j", "q"],
    "cancel-command": [OPEN, "k:set wrap", ESC, "j", "q"],
    "edit-command": [OPEN, "j:set num", "\x7f", "mber", "\r", "q"],
    "open-command": [OPEN + ":set nonumber\r", "j", "q"],
    "fast-dir": [OPEN, "Dsrc", "\r", "k", "q"],
    "keep-search": [OPEN, "/", "ma", "\x1b[13;2u", "j", "\r", ESC, "q"],
    "reveal": [OPEN, "/", "main", "\x1b[13;5u", "j", "q"],
    "search-edit": [OPEN, "/", "main", "\x1b[D", "\x7f", "\x01", "\x05", "\x15", ESC, "q"],
    "search-nav": [OPEN, "/", "a", "\x1b[B", "\x1b[A", "\x10", "\x0e", ESC, "q"],
    "search-narrow": [(48, 12), OPEN, "/", "a", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "\x7f", ESC],
    "search-limit": [OPEN, "/word", "\x1b[B", "\x10", "\x1b[13;2u", "G", "k", "q"],
    "search-many": [(64, 12), OPEN, "/word", "\x0e" * 12, "\x10" * 6, ESC, "q"],
    "search-blank": [OPEN, "/", "\r", "j", "q"],
    "search-filter": [OPEN, "fma", "\r", "j", "\x18", "j", "q"],
    "search-escape": [OPEN, "/read", ESC + "q"],
    "search-folder": [OPEN, "/docs", "\r", "j", "q"],
    "search-folder-only": [OPEN, "Dmain", "\r", ESC, "q"],
    "search-parent": [OPEN, "/child", "\x10", "\r", "k", "q"],
    "search-paste": [OPEN, "/", "\x1b[200~a.txt\x1b[201~", "\x1b[13;5u", "j", "q"],
    "search-light": [OPEN, "/", "a", "\x0e", "\x10", ESC, "q"],
    "search-nord": [OPEN, "/ma", "\x0e", "\x10", ESC, "q"],
    "search-glyphs": [OPEN, "/雪", "\x0e", "\x10", "\x7f", "界", ESC, "q"],
    "search-rapid": [OPEN, "/qdxp", "\x15", "a", "\x03", "q"],
    "search-early": [OPEN + "/main", "\x0e", ESC, "q"],
    "search-status": [OPEN, "\t", "/", "a", "\x1b[13;2u", "j", ESC, "q"],
    "search-restore": [OPEN, "kk", "l", "/", "extra", ESC, "k", "q"],
    "search-mouse": [OPEN, "/a", "\x1b[<0;8;6M\x1b[<0;8;6m", "\x0e", ESC, "q"],
    "tree-help": [OPEN, "\x1bOP", ESC, "q"],
    "search-help": [OPEN, "/", "ma", "\x1bOP", ESC, ESC, "q"],
    "search-shortcut": [OPEN, "/", "ma", "\x1b/", ESC, ESC, "q"],
    "search-tab": [OPEN, "/re", "\t", "\x1b[Z", ESC, "q"],
    "search-punctuation": [OPEN, "/a", "<", ">", "!", "?", ":", ESC, "q"],
    "search-multi": [OPEN, "/", "\x1b[200~ma\nte\x1b[201~", "\x01", "\x05", ESC, "q"],
    "search-words": [OPEN, "/src ma", "\x17", "a", "\x1b[13;5u", ESC, "q"],
}
assert CASES.keys().isdisjoint(SEARCH)
CASES.update(SEARCH)


def setup(root, env, case):
    git(root, env, "init", "-q", "-b", "topic/demo")
    (root / ".git/info/exclude").write_text("/config/\n/cache/\n/state/\n/data/\n/tmp/\nignored/\n*.tmp\n")
    for rel in ("lib", "docs", "src/more", "ignored", "empty"):
        (root / rel).mkdir()
    for path in (
        "src/more/child.txt", "src/a.txt", "lib/main.lua", "Cargo.toml", "README.md",
        ".hidden", "docs/help.md", "a.txt", "Z.txt",
    ):
        (root / path).write_text(f"content in {path}\n")
    git(root, env, "add", ".")
    git(root, env, "commit", "-qm", "base")
    if case != "plain":
        (root / "src/a.txt").write_text("edited\n")
        (root / "docs/added.markdown").write_text("new\n")
        (root / "extra.py").write_text("# extra\n")
        (root / "masked.tmp").touch()
        (root / "Z.txt").unlink()
    if case in ("many", "hundreds", "counts", "pagewheel", "scroll-tall", "move-top", "search-limit", "search-many"):
        for i in range(300 if case == "hundreds" else 59):
            (root / f"word-{i:03}.txt").touch()
    if case == "glyphs":
        for ext in "js ts tsx jsx json toml rs lua md markdown lock sh zsh fish c cpp py txt vim go".split():
            (root / f"any.{ext}").touch()
    if case == "nested":
        (root / "src/more/sub").mkdir()
        (root / "src/more/sub/one.txt").touch()
    if case == "colors":
        (root / "renamed").write_text("add")
        git(root, env, "add", "renamed")
        git(root, env, "mv", "a.txt", "new name.txt")
    if case == "search-glyphs":
        (root / "snow-雪🌊.md").touch()
        (root / "src/雪と世界.md").touch()
    if case == "long":
        (root / "this is a very long path with a wide character-雪.rs").write_text("fn wide(){}\n")
        (root / "other-name-that-is-a-very-long-one-indeed").mkdir()


def run(exe, reference, case, home):
    options = ["key_hints.enabled=false", "completion.auto_trigger=false"]
    extra = {
        "helix": "editing_model=helix",
        "nord": "theme=nord.json",
        "search-nord": "theme=nord.json",
        "search-light": "theme=red-light.json",
        "remap": 'keys.normal."Ctrl-e"=MoveDown',
        "shortcut": 'keys.normal." "."."={PluginCommand="NeoTreeFileWorkspace"}',
        "disabled": 'disabled_plugins=["neotree"]',
        "light": "theme=red-light.json",
    }
    if case in extra:
        options.append(extra[case])
    frames = []
    content = "abc" + SOURCE if case == "type-fresh" else SOURCE
    with first_launch(
        exe, reference, home=home, content=content, name="src/main.rs",
        options=options, prepare=lambda root, env: setup(root, env, case),
    ) as (ed, cfg):
        root = cfg.parents[1]
        index = git(root, ed.env, "ls-files", "--stage", "-z")
        alternate = root / "src/a.txt"
        original = alternate.read_bytes()
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        first_open = True
        for step in ["", *CASES[case]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step == "ADD":
                (root / "src/intro.txt").touch()
                ed.sees("intro.txt")
            elif step == "RENAME":
                (root / "src/intro.txt").rename(root / "src/jump.txt")
                ed.sees("jump.txt")
            elif step == "HIDE":
                (root / "src/.ignore").write_text("jump.txt\n")
                ed.wait(lambda: "jump.txt" not in ed.screen and ".ignore" in ed.screen)
            elif step:
                ed.send(step, frame=False)

            # The worker publishes the listings, reveal and Git badges
            # separately. Layout changes can also trigger another publication.
            opening = isinstance(step, str) and step.startswith((OPEN, ":", " ."))
            if opening and first_open:
                first_open = False
                # A fresh tree first publishes a loading row, then its
                # children and the reveal. Wait for the actual file before
                # sending any navigation. Bursts test those phases directly.
                if case not in ("disabled", "remap", "helix", "nickname", "explorer") and not (
                    step.startswith(OPEN) and step != OPEN
                ):
                    def revealed():
                        tree = [ed.lines.get(y, "")[:30] for y in range(1, ed.rows - 1)]
                        return any("main.rs" in line for line in tree) and (
                            case in ("dir", "dir-activate", "plain") or any("" in line for line in tree)
                        )

                    ed.wait(revealed, timeout=8)
            if case == "search-nav" and step == "a":
                # The query appears before its results. Arrow keys here should
                # exercise the filtered list even when the scan takes longer.
                ed.wait(lambda: "a.txt" in ed.lines.get(2, "")[:30] and "/a" in ed.screen, timeout=8)
            if case == "search-jump" and step == "read":
                # Enter opens the selected result. Wait for the filtered tree,
                # even if the debounce and scan span several redraws.
                ed.wait(lambda: "README.md" in ed.lines.get(2, "") and "/read" in ed.screen, timeout=8)
            if case in SEARCH:
                # Lua waits for a 60 ms pause in typing before requesting paths.
                settle(ed, 0.65 if opening else 0.36)
            else:
                settle(ed, 0.64 if opening else 0.48 if not step or step in ("ADD", "RENAME", "HIDE") else 0.19)
            if case == "help-repeat":
                if step == "?":
                    ed.sees("Neo-tree keys")
                if step in ("\r", ESC):
                    ed.wait(lambda: "Neo-tree keys" not in ed.screen and "main.rs" in ed.screen)
                assert "stopped for this session" not in ed.screen
            assert alternate.read_bytes() == original
            frames.append((*grid(ed), styled_cells(ed)))
        assert git(root, ed.env, "ls-files", "--stage", "-z") == index
    return frames


def compare(red, cases):
    total = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-neo-", dir="/tmp") as tmp:
            # The root name is a visible tree label. Each editor receives
            # an independent workspace with the same spelling.
            home = Path(tmp) / "project"
            before = run(red, True, case, home)
            home.rename(home.with_name("reference"))
            after = run(BINARY, False, case, home)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failed += 1
    print(f"{total-failed}/{total} styled NeoTree frames, {len(cases)} unchanged Git indexes.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
