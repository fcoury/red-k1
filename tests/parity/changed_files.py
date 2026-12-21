"""Compare Helix Space g, its Git child, previews, edit targets and jump history."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import SOURCE, git, prepare, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

OPEN = " g"
ESC = "\x1b"
NEXT = "\x0e"
PREV = "\x10"
WALK = [OPEN, NEXT, NEXT, NEXT, NEXT, NEXT, PREV, ESC]
CASES = {
    "changed": WALK,
    "one": [OPEN, "\r", "j", OPEN, ESC],
    "clean": [OPEN, "x", "\r", ESC],
    "empty": [OPEN, "\r", ESC],
    "outside": [OPEN, "foo", "\r", ESC],
    "filter": [OPEN, "extra.rs", "\r", "\x0f", "\t"],
    "early": [OPEN + "more/", "\r", "\x0f", "\t"],
    "spaces": [OPEN, "new fi", "\r", "\x0f"],
    "deleted": [OPEN, "zapped.txt", "\r", "j", "\x0f"],
    "choose": ["j", OPEN, "\r", "\x0f", "\t"],
    "vertical": [OPEN, "extra.rs", "\x16", "\x17w", "\x17o"],
    "horizontal": [OPEN, "notes.md", "\x13", "\x17w", "\x17o"],
    "narrow": [(42, 15), OPEN, NEXT, "m.", NEXT, ESC],
    "tiny": [(20, 9), OPEN, NEXT, ESC],
    "wide": [(148, 34), OPEN, NEXT, NEXT, NEXT, NEXT, ESC],
    "light": WALK,
    "top": [OPEN, "m.", NEXT, "o", "\x15", "!!!", "\x7f", ESC],
    "reopen": [OPEN, "notes.md", "\r", OPEN, "\x1b[A", "\x1b[B", ESC],
    "rapid": [OPEN + ESC, OPEN + ESC, OPEN, NEXT, ESC],
    "modified": ["A!", ESC, OPEN, "sample.rs", "\r", "u"],
    "rename": [OPEN, NEXT, NEXT, NEXT, "new ", NEXT, "\r"],
    "utf8": [OPEN, "雪", "\r", "\x0f"],
    "many": [OPEN, "\x1b[6~", "\x1b[6~", "\x1b[5~", "file12.txt", "\r"],
    "hide": [OPEN, "\x1bOS", NEXT, "\x1bp", NEXT, "\x1bp", ESC, OPEN, ESC],
    "history": [OPEN, "extra.rs", "\r", OPEN, "\x08", "\x0c", "\x08", ESC],
    "long": [OPEN, "long+.txt", "\x06", "\x06", "\x02", "\x15", "\x06", "\x04", ESC],
    "pagetall": [(135, 37), OPEN, "long+.txt", "\x06", "\x06", "\x02", "\x06", ESC],
    "large": [OPEN, "long+.txt", "\x06", "\x06", "\x02", "\x15", "\x06", "\x04", ESC],
    "huge": [OPEN, "long+.txt", "\x06", "\x06", "\x02", ESC],
    "binary": [OPEN, "raw.bin", ESC],
    "nul": [OPEN, "raw.bin", ESC],
    "save": [OPEN, "new file.txt", "\r", "A!", ESC, ":w\r", "u", ":w\r", "\x0f"],
    "wheel": [OPEN, "\x1b[<65;23;15M", "\x1b[<65;23;8M", "\x1b[<64;23;18M", ESC],
    "click": [OPEN, "\x1b[<0;22;16M", "\x1b[<0;22;16m", ESC],
    "match": [OPEN, "more", "\x1b[D", "\x01", "\x05", "\x17", "\x7f", ESC],
    "manymore": [OPEN, "\x04", "\x04", "\x15", "\x06", "\x02", "\x1bOS", "\x06", "\x02", ESC],
    "tabs": [OPEN, "\t", "\t", "\x1b[Z", "\t", ESC],
    "tabfile": [OPEN, "raw+.txt", ESC],
    "dotted": [OPEN, "nested.txt", "\r", "\x0f"],
    "staged": [OPEN, "conflict", "\r", "\x0f"],
    "paste": [OPEN, "\x1b[200~extra.rs\nsecond\x1b[201~", "\r", "\x0f"],
    "refresh": [OPEN, "\x06", "\x02", "\x04", "\x15", ESC],
    "deep": [(147, 44), OPEN, "entry+", "\x04" * 20, "\r", "\x0f"],
    "delayed": [OPEN, "extra.rs", ESC, OPEN, NEXT, "release", "extra.rs", "\r"],
    "error": [OPEN, "z", "\r", ESC],
    "end": [OPEN, "long+.txt", "\x06", "\x06", "\x06", "\x06", "\x06", "\x06", "\x02", ESC],
    "resize": [OPEN, "long+.txt", (136, 31), "\x06", (72, 19), "\x02", ESC],
    "wide-line": [OPEN, "wide+.txt", "\x06", ESC],
    "limit": [(230, 31), OPEN, "limit+.txt", "\x06", ESC],
    "utf8-error": [(256, 29), OPEN, "raw.bin", ESC],
    "incomplete": [(256, 29), OPEN, "raw.bin", ESC],
}


def setup(root, env, name):
    prepare(root, env, name)
    if name == "deep":
        for i in range(550):
            (root / f"entry+{i:03}.txt").write_text(f"entry {i:03}\n")
    if name == "rename":
        git(root, env, "mv", "notes.md", "new notes.md")
        (root / "added file.rs").write_text("fn added() {}\n")
        git(root, env, "add", "added file.rs")
    if name == "utf8":
        (root / "more/雪🌊.txt").write_text("wave\n")
    if name in ("many", "manymore"):
        for i in range(50):
            (root / f"file{i:02}.txt").write_text(f"row {i:02}\n")

    if name in ("long", "pagetall", "large", "huge", "end", "resize"):
        count = {"large": 8000, "huge": 280000, "resize": 4100}.get(name, 43)
        with (root / "long+.txt").open("w") as f:
            for i in range(count):
                f.write(f"row number {i:06}\n")
    if name == "limit":
        (root / "limit+.txt").write_bytes(b"x" * (8 * 1024 * 1024 + 1))
    if name == "wide-line":
        (root / "wide+.txt").write_text("start " + "雪" * 820000 + "\nnext line\n")
    if name == "utf8-error":
        (root / "raw.bin").write_bytes(b"test \xf0\x9f\x8c!\n")
    if name == "incomplete":
        (root / "raw.bin").write_bytes(b"test \xe2\x82")
    if name == "binary":
        (root / "raw.bin").write_bytes(b"raw\xffdata\n")
    if name == "nul":
        (root / "raw.bin").write_bytes(b"zero\0bytes\n")
    if name == "tabfile":
        (root / "raw+.txt").write_text("a\tb\tc\n\tindented\n")
    if name == "dotted":
        (root / "abc..").mkdir()
        (root / "abc../nested.txt").write_text("nested\n")
    if name == "staged":
        (root / "conflict").write_text("one\n")
        git(root, env, "add", "conflict")
        (root / "conflict").unlink()
    if name in ("delayed", "error"):
        # Hold just the first picker scan. Git commands for the status line,
        # the new picker and our index snapshots still run normally.
        wrapper = root / ".git/git"
        wrapper.write_text("""#!/bin/sh
case " $* " in
  *" --porcelain=v1 -z --untracked-files=all "*)
    test "$GIT_OPTIONAL_LOCKS" = 0 || exit 80
    if mkdir "$HOME/.git/started" 2>/dev/null; then
      if test -e "$HOME/.git/fail"; then
        echo "cannot read fixture index" >&2
        exit 1
      fi
      for _ in $(seq 1 400); do
        if test -e "$HOME/.git/release"; then
          printf '?? stale.txt\\0'
          exit 0
        fi
        sleep 0.025
      done
      exit 81
    fi
    touch "$HOME/.git/replacement"
  ;;
esac
exec /usr/bin/git "$@"
""")
        wrapper.chmod(0o700)
        env["PATH"] = f"{wrapper.parent}:{env['PATH']}"
        if name == "error":
            (root / ".git/fail").touch()



def snapshot(ed):
    rows, cursor, native = grid(ed)
    cells = styled_cells(ed)
    for y, line in enumerate(rows, 1):
        if "Reading Git status…" in line:
            # The spinner's phase depends on the process start time.
            pos = line.index("Reading Git status…") - 2
            assert line[pos] in "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", line
            rows[y - 1] = line[:pos] + "⠋" + line[pos + 1:]
            cells = [
                (row, x, "⠋" if (row, x) == (y, pos) else ch, *style)
                for row, x, ch, *style in cells
            ]
    return rows, cursor, native, cells


def files(root):
    ignored = {".git", "config", "cache", "state", "data"}
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.relative_to(root).parts[0] not in ignored and path.is_file()
    }


def run(exe, reference, name, home):
    options = ["editing_model=helix", "key_hints.enabled=false", "completion.auto_trigger=false"]
    if name == "light":
        options.append("theme=red-light.json")
    if name == "top":
        options.append("picker.input_position=top")
    frames, indexes = [], []
    with first_launch(
        exe, reference, name="sample.rs", content=SOURCE, options=options, home=home,
        prepare=lambda root, env: setup(root, env, name),
    ) as (ed, cfg):
        root = cfg.parents[1]
        expected = files(root)
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for i, step in enumerate(["", *CASES[name]]):
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step == "release":
                (root / ".git/release").touch()
            elif step:
                ed.send(step, frame=False)
            if name == "deep" and i == 4:
                # All twenty Ctrl-D commands must finish before Enter.
                ed.sees("entry 549")
            if name == "delayed":
                if i == 1:
                    ed.wait((root / ".git/started").exists)
                    ed.sees("Reading Git status…")
                if i == 4:
                    ed.wait((root / ".git/replacement").exists)
                    ed.sees("notes.md")
            if name == "error" and i == 1:
                ed.sees("cannot read fixture index")
            if step == ":w\r":
                text = "fresh file!" if i == 6 else "fresh file"
                expected[Path("new file.txt")] = (text + "\n").encode()
                ed.sees("written")
            opening = isinstance(step, str) and step.startswith(OPEN)
            settle(ed, 0.35 if opening or not step else 0.18)
            if name == "delayed":
                assert "stale.txt" not in ed.screen
                if i == 2:
                    assert "Reading Git status…" in ed.screen and "extra.rs" in ed.screen
                if i == 8:
                    assert "fn another()" in ed.screen
            assert files(root) == expected, (name, step)
            if name != "outside":
                index = git(root, ed.env, "ls-files", "--stage", "-z")
                assert not indexes or indexes[0] == index, (name, step)
                indexes.append(index)
            frames.append(snapshot(ed))
    return frames, indexes


def compare(red, cases):
    total = failed = checks = 0
    for name in cases:
        # Fuzzy matches may start in the absolute path, including the
        # random suffix. Each run gets a fresh home at the same name.
        with tempfile.TemporaryDirectory(prefix="rk-ui-", dir="/tmp") as tmp:
            home = Path(tmp) / "project"
            before, expected = run(red, True, name, home)
            home.rename(home.with_name("reference"))
            after, actual = run(BINARY, False, name, home)
        assert expected == actual, name
        checks += len(actual)
        for i, (old, new) in enumerate(zip(before, after, strict=True)):
            total += 1
            if diff := difference(old, new):
                print(name, i, diff)
                failed += 1
    print(f"{total - failed}/{total} styled changed-file screens, {checks} Git indexes and {total} working trees.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
